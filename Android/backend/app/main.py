import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import case, desc, or_
from sqlalchemy.orm import Session, joinedload, selectinload

from .agent_bridge import build_agent_location_payload, get_tourist_agent
from .database import Base, SessionLocal, engine, get_db
from .models import Review, ReviewMedia, User, UserSession
from .schemas import (
    AgentChatRequest,
    AgentChatResponse,
    AgentStatusResponse,
    AuthResponse,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    ReviewDeleteRequest,
    ReviewLikeRequest,
    ReviewListResponse,
    ReviewResponse,
    UserResponse,
)
from .security import create_session_token, hash_password, session_expiry, verify_password


app = FastAPI(title="SightSage API", version="0.1.0")
APP_TZ = timezone(timedelta(hours=8))
UPLOADS_DIR = Path(__file__).resolve().parents[1] / "data" / "uploads" / "reviews"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
MEDIA_ROUTE_ROOT = "/uploads/reviews"
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR.parent), name="uploads")


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(bind=engine)
    ensure_user_profile_column()
    seed_default_reviews()


def ensure_user_profile_column() -> None:
    with engine.begin() as connection:
        columns = [row[1] for row in connection.exec_driver_sql("PRAGMA table_info(users)").all()]
        if "tourist_profile_id" not in columns:
            connection.exec_driver_sql("ALTER TABLE users ADD COLUMN tourist_profile_id VARCHAR(128)")


def seed_default_reviews() -> None:
    db = SessionLocal()
    try:
        demo_users = [
            ("TrailNote", "19900000001", "U00001"),
            ("\u5c0f\u6eaa", "19900000002", "U00002"),
            ("\u963f\u9065", "19900000003", "U00003"),
            ("Maple", "19900000004", "U00004"),
            ("Voya", "19900000005", "U00005"),
        ]

        users_by_phone: dict[str, User] = {}
        for name, phone, tourist_profile_id in demo_users:
            user = db.query(User).filter(User.phone == phone).first()
            if user is None:
                salt_hex, password_hash_hex = hash_password("12345678")
                user = User(
                    name=name,
                    phone=phone,
                    password_salt=salt_hex,
                    password_hash=password_hash_hex,
                    tourist_profile_id=tourist_profile_id,
                )
                db.add(user)
                db.flush()
            elif user.tourist_profile_id != tourist_profile_id:
                user.tourist_profile_id = tourist_profile_id
                db.add(user)
            users_by_phone[phone] = user

        now_local = datetime.now(APP_TZ)

        def local_to_utc_naive(dt: datetime) -> datetime:
            return dt.astimezone(timezone.utc).replace(tzinfo=None)

        seeded_reviews = [
            (
                "19900000001",
                "\u6d77\u8fb9\u6808\u9053\u65e5\u51fa",
                "\u5efa\u8bae\u65e9\u4e0a9\u70b9\u524d\u53bb\uff0c\u5149\u7ebf\u67d4\u548c\uff0c\u62cd\u7167\u975e\u5e38\u51fa\u7247\u3002\u6808\u9053\u8d70\u8d77\u6765\u4e5f\u5f88\u8f7b\u677e\uff0c\u5f88\u9002\u5408\u6563\u6b65\u770b\u6d77\u3002",
                5,
                18,
                local_to_utc_naive(now_local.replace(hour=9, minute=20, second=0, microsecond=0)),
            ),
            (
                "19900000002",
                "\u53e4\u9547\u591c\u6e38\u5efa\u8bae",
                "\u53e4\u8857\u665a\u4e0a\u4eae\u706f\u4e4b\u540e\u6c1b\u56f4\u5f88\u597d\uff0c\u8fb9\u8d70\u8fb9\u5403\u5c0f\u5403\u5f88\u8212\u670d\u3002\u8def\u7ebf\u4e0d\u96be\uff0c\u5f88\u9002\u5408\u7b2c\u4e00\u6b21\u6765\u7684\u6e38\u5ba2\u3002",
                4,
                15,
                local_to_utc_naive((now_local - timedelta(days=1)).replace(hour=19, minute=30, second=0, microsecond=0)),
            ),
            (
                "19900000003",
                "\u89c2\u666f\u53f0\u548c\u5496\u5561\u9986",
                "\u5c71\u9876\u89c2\u666f\u53f0\u98ce\u6bd4\u8f83\u5927\uff0c\u4f46\u662f\u89c6\u91ce\u771f\u7684\u5f88\u5f00\u9614\u3002\u65c1\u8fb9\u7684\u5496\u5561\u9986\u53ef\u4ee5\u4f11\u606f\uff0c\u9002\u5408\u770b\u5b8c\u5915\u9633\u518d\u4e0b\u5c71\u3002",
                5,
                11,
                local_to_utc_naive((now_local - timedelta(days=3)).replace(hour=16, minute=15, second=0, microsecond=0)),
            ),
            (
                "19900000004",
                "Old town photo walk",
                "Start from the east gate in late afternoon, then stay for the evening lights. The snack alley gets busy after 7pm but the atmosphere is worth it.",
                4,
                9,
                local_to_utc_naive((now_local - timedelta(days=6)).replace(hour=14, minute=10, second=0, microsecond=0)),
            ),
            (
                "19900000005",
                "Lakeside slow morning",
                "Renting a bike near the visitor center is a good call. The lakeside route is flat, scenic, and much quieter before the tour groups arrive.",
                5,
                7,
                local_to_utc_naive((now_local - timedelta(days=10)).replace(hour=8, minute=40, second=0, microsecond=0)),
            ),
        ]

        for phone, title, content, rating, likes_count, created_at in seeded_reviews:
            existing = db.query(Review).filter(Review.title == title).first()
            if existing is None:
                db.add(
                    Review(
                        user_id=users_by_phone[phone].id,
                        title=title,
                        content=content,
                        rating=rating,
                        likes_count=likes_count,
                        created_at=created_at,
                    )
                )
            else:
                existing.user_id = users_by_phone[phone].id
                existing.content = content
                existing.rating = rating
                existing.likes_count = likes_count
                existing.created_at = created_at

        db.commit()
    finally:
        db.close()


def build_media_url(request: Request, file_url: str) -> str:
    if file_url.startswith("http://") or file_url.startswith("https://"):
        return file_url
    return str(request.base_url).rstrip("/") + file_url


def review_to_response(review: Review, request: Request) -> ReviewResponse:
    created_at = review.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    image_urls = [build_media_url(request, item.file_url) for item in review.media_items if item.media_type == "image"]
    video_urls = [build_media_url(request, item.file_url) for item in review.media_items if item.media_type == "video"]
    return ReviewResponse(
        id=review.id,
        user_name=review.user.name,
        user_phone=review.user.phone,
        title=review.title,
        content=review.content,
        rating=review.rating,
        likes_count=review.likes_count,
        created_at=created_at.isoformat(),
        image_urls=image_urls,
        video_urls=video_urls,
    )


def validate_review_payload(title: str, content: str, rating: int) -> tuple[str, str]:
    clean_title = title.strip()
    clean_content = content.strip()
    if not clean_title:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Title is required")
    if not clean_content:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Content is required")
    if len(clean_title) > 120:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Title is too long")
    if len(clean_content) > 1000:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Content is too long")
    if rating < 1 or rating > 5:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Rating must be between 1 and 5")
    return clean_title, clean_content


def classify_media(upload: UploadFile) -> str:
    content_type = (upload.content_type or "").lower()
    if content_type.startswith("image/"):
        return "image"
    if content_type.startswith("video/"):
        return "video"
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only image and video files are supported")


def save_uploaded_media(review_id: int, media_files: list[UploadFile]) -> list[tuple[ReviewMedia, Path]]:
    saved_items: list[tuple[ReviewMedia, Path]] = []
    for index, upload in enumerate(media_files):
        media_type = classify_media(upload)
        suffix = Path(upload.filename or "").suffix[:10]
        filename = f"review_{review_id}_{uuid4().hex}{suffix}"
        target_path = UPLOADS_DIR / filename
        with target_path.open("wb") as output:
            shutil.copyfileobj(upload.file, output)
        media = ReviewMedia(
            review_id=review_id,
            media_type=media_type,
            file_url=f"{MEDIA_ROUTE_ROOT}/{filename}",
            file_name=upload.filename or filename,
            mime_type=upload.content_type or "application/octet-stream",
            sort_order=index,
        )
        saved_items.append((media, target_path))
    return saved_items


def delete_uploaded_files(media_items: list[ReviewMedia]) -> None:
    uploads_root = UPLOADS_DIR.resolve()
    for item in media_items:
        candidate = uploads_root / Path(item.file_url).name
        try:
            resolved = candidate.resolve()
        except FileNotFoundError:
            continue
        if resolved.parent == uploads_root and resolved.exists():
            resolved.unlink(missing_ok=True)


def get_user_by_phone(db: Session, phone: str) -> User:
    user = db.query(User).filter(User.phone == phone.strip()).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _session_response(session: UserSession) -> dict[str, str]:
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return {
        "token": session.token,
        "expires_at": expires_at.isoformat(),
    }


def create_user_session(db: Session, user: User) -> UserSession:
    session = UserSession(
        token=create_session_token(),
        user_id=user.id,
        expires_at=session_expiry(),
        revoked_at=None,
        is_current=True,
    )
    db.add(session)
    db.flush()
    return session


def revoke_user_sessions(db: Session, user_id: int) -> None:
    now = _utcnow().replace(tzinfo=None)
    sessions = db.query(UserSession).filter(UserSession.user_id == user_id, UserSession.revoked_at.is_(None)).all()
    for session in sessions:
        session.revoked_at = now
        session.is_current = False
        db.add(session)


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Authorization header")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Authorization header")
    return token.strip()


def get_current_session(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> UserSession:
    token = extract_bearer_token(authorization)
    session = (
        db.query(UserSession)
        .options(joinedload(UserSession.user))
        .filter(UserSession.token == token)
        .first()
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    if session.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked")
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= _utcnow():
        session.revoked_at = _utcnow().replace(tzinfo=None)
        session.is_current = False
        db.add(session)
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    return session


def get_optional_current_session(
    authorization: str | None,
    db: Session,
) -> UserSession | None:
    if not authorization:
        return None
    try:
        token = extract_bearer_token(authorization)
    except HTTPException:
        return None
    session = (
        db.query(UserSession)
        .options(joinedload(UserSession.user))
        .filter(UserSession.token == token)
        .first()
    )
    if session is None or session.revoked_at is not None:
        return None
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= _utcnow():
        session.revoked_at = _utcnow().replace(tzinfo=None)
        session.is_current = False
        db.add(session)
        db.commit()
        return None
    return session


def get_current_user(session: UserSession = Depends(get_current_session)) -> User:
    return session.user


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    phone = payload.phone.strip()
    name = payload.name.strip()
    existing_user = db.query(User).filter(User.phone == phone).first()
    if existing_user is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Phone already registered")

    salt_hex, password_hash_hex = hash_password(payload.password)
    user = User(name=name, phone=phone, password_salt=salt_hex, password_hash=password_hash_hex)
    db.add(user)
    db.flush()
    session = create_user_session(db, user)
    db.commit()
    db.refresh(user)
    db.refresh(session)
    return AuthResponse(
        message="Register success",
        user=UserResponse.model_validate(user),
        session=_session_response(session),
    )


@app.post("/api/v1/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    phone = payload.phone.strip()
    user = db.query(User).filter(User.phone == phone).first()
    if user is None or not verify_password(payload.password, user.password_salt, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid phone or password")
    session = create_user_session(db, user)
    db.commit()
    db.refresh(session)
    return AuthResponse(
        message="Login success",
        user=UserResponse.model_validate(user),
        session=_session_response(session),
    )


@app.get("/api/v1/auth/me", response_model=AuthResponse)
def auth_me(session: UserSession = Depends(get_current_session)) -> AuthResponse:
    return AuthResponse(
        message="Session active",
        user=UserResponse.model_validate(session.user),
        session=_session_response(session),
    )


@app.post("/api/v1/auth/logout", response_model=AuthResponse)
def logout(
    session: UserSession = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> AuthResponse:
    session.revoked_at = _utcnow().replace(tzinfo=None)
    session.is_current = False
    db.add(session)
    db.commit()
    return AuthResponse(message="Logout success", user=UserResponse.model_validate(session.user), session=None)


@app.post("/api/v1/auth/change-password", response_model=AuthResponse)
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AuthResponse:
    user = get_user_by_phone(db, payload.phone)
    if user.id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot change another user's password")
    if not verify_password(payload.current_password, user.password_salt, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")

    salt_hex, password_hash_hex = hash_password(payload.new_password)
    user.password_salt = salt_hex
    user.password_hash = password_hash_hex
    db.add(user)
    revoke_user_sessions(db, user.id)
    db.commit()
    db.refresh(user)
    return AuthResponse(message="Password changed successfully", user=UserResponse.model_validate(user), session=None)


@app.get("/api/v1/reviews", response_model=ReviewListResponse)
def list_reviews(
    request: Request,
    scope: str = Query(default="hot", pattern="^(hot|mine)$"),
    q: str = Query(default=""),
    period: str = Query(default="all", pattern="^(all|day|week)$"),
    phone: str = Query(default=""),
    db: Session = Depends(get_db),
) -> ReviewListResponse:
    query = db.query(Review).options(joinedload(Review.user), selectinload(Review.media_items))

    if scope == "mine":
        if not phone.strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Phone is required for mine scope")
        user = get_user_by_phone(db, phone)
        query = query.filter(Review.user_id == user.id)

    now_local = datetime.now(APP_TZ)
    if period == "day":
        day_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
        query = query.filter(Review.created_at >= day_start.astimezone(timezone.utc).replace(tzinfo=None))
    elif period == "week":
        week_start = (now_local - timedelta(days=now_local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        query = query.filter(Review.created_at >= week_start.astimezone(timezone.utc).replace(tzinfo=None))

    normalized_q = q.strip()
    if normalized_q:
        like_value = f"%{normalized_q}%"
        query = query.join(Review.user).filter(
            or_(
                Review.title.ilike(like_value),
                Review.content.ilike(like_value),
                User.name.ilike(like_value),
            )
        )
        relevance = case(
            (Review.title.ilike(like_value), 3),
            (Review.content.ilike(like_value), 2),
            (User.name.ilike(like_value), 1),
            else_=0,
        )
        query = query.order_by(desc(relevance), desc(Review.likes_count), desc(Review.created_at))
    elif scope == "hot":
        query = query.order_by(desc(Review.likes_count), desc(Review.created_at))
    else:
        query = query.order_by(desc(Review.created_at))

    reviews = query.limit(100).all()
    return ReviewListResponse(items=[review_to_response(item, request) for item in reviews])


@app.post("/api/v1/reviews", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
def create_review(
    request: Request,
    phone: str = Form(...),
    title: str = Form(...),
    content: str = Form(...),
    rating: int = Form(...),
    media_files: list[UploadFile] | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewResponse:
    user = get_user_by_phone(db, phone)
    if user.id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot create a review for another user")
    clean_title, clean_content = validate_review_payload(title, content, rating)
    attachments = media_files or []
    if len(attachments) > 6:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At most 6 attachments are allowed")
    review = Review(
        user_id=user.id,
        title=clean_title,
        content=clean_content,
        rating=rating,
        likes_count=0,
    )
    saved_items: list[tuple[ReviewMedia, Path]] = []
    try:
        db.add(review)
        db.flush()
        saved_items = save_uploaded_media(review.id, attachments)
        for media, _ in saved_items:
            db.add(media)
        db.commit()
    except HTTPException:
        db.rollback()
        for _, path in saved_items:
            path.unlink(missing_ok=True)
        raise
    except Exception:
        db.rollback()
        for _, path in saved_items:
            path.unlink(missing_ok=True)
        raise
    review = (
        db.query(Review)
        .options(joinedload(Review.user), selectinload(Review.media_items))
        .filter(Review.id == review.id)
        .one()
    )
    return review_to_response(review, request)


@app.post("/api/v1/reviews/{review_id}/like", response_model=ReviewResponse)
def like_review(
    review_id: int,
    payload: ReviewLikeRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewResponse:
    user = get_user_by_phone(db, payload.phone)
    if user.id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot like as another user")
    review = (
        db.query(Review)
        .options(joinedload(Review.user), selectinload(Review.media_items))
        .filter(Review.id == review_id)
        .first()
    )
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    review.likes_count += 1
    db.add(review)
    db.commit()
    db.refresh(review)
    review = (
        db.query(Review)
        .options(joinedload(Review.user), selectinload(Review.media_items))
        .filter(Review.id == review.id)
        .one()
    )
    return review_to_response(review, request)


@app.delete("/api/v1/reviews/{review_id}", response_model=ReviewListResponse)
def delete_review(
    review_id: int,
    payload: ReviewDeleteRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReviewListResponse:
    user = get_user_by_phone(db, payload.phone)
    if user.id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete as another user")
    review = (
        db.query(Review)
        .options(joinedload(Review.user), selectinload(Review.media_items))
        .filter(Review.id == review_id)
        .first()
    )
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    if review.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete another user's review")
    media_items = list(review.media_items)
    db.delete(review)
    db.commit()
    delete_uploaded_files(media_items)
    remaining = (
        db.query(Review)
        .options(joinedload(Review.user), selectinload(Review.media_items))
        .filter(Review.user_id == user.id)
        .order_by(desc(Review.created_at))
        .all()
    )
    return ReviewListResponse(items=[review_to_response(item, request) for item in remaining])


@app.post("/api/v1/agent/chat", response_model=AgentChatResponse)
def agent_chat(
    payload: AgentChatRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> AgentChatResponse:
    try:
        agent = get_tourist_agent()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Agent service is unavailable: {exc}",
        ) from exc

    location = build_agent_location_payload(
        location=payload.location,
        location_name=payload.location_name,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )

    try:
        current_session = get_optional_current_session(authorization, db)
        authenticated_tourist_id = None
        behavior_profile = None
        if current_session is not None:
            authenticated_tourist_id = (current_session.user.tourist_profile_id or "").strip() or None
            profile_store = getattr(agent, "profile_store", None)
            if profile_store is not None and authenticated_tourist_id:
                behavior_profile = profile_store.get(authenticated_tourist_id)

        result = agent.ask(
            text=payload.text,
            session_id=payload.session_id,
            tourist_id=authenticated_tourist_id,
            behavior_profile=behavior_profile,
            voice_transcript=payload.voice_transcript or None,
            image_urls=payload.image_urls,
            location=location,
            user_emotion=payload.user_emotion or None,
            search_mode=payload.search_mode,
        )
    except Exception as exc:
        safe_location = location if isinstance(location, dict) else {}
        return AgentChatResponse(
            status="degraded",
            session_id=payload.session_id,
            answer="当前外部检索服务暂时不可用，我已经保留了你的问题和位置。你可以稍后重试，或者把问题问得更具体一些，例如“附近卫生间”“附近适合拍照的地方”“去某个地点怎么走”。",
            sources=[],
            location_status=safe_location,
            facility_plan=None,
            route_plan=None,
            weather=None,
            decision={
                "intent": "error",
                "tools": [],
                "resolved_tools": [],
                "fallback_tools": [],
                "search_mode": payload.search_mode,
                "decision_source": "error",
                "notes": "",
            },
            query_analysis=None,
            tool_results=[],
            assistant_mode="error",
            suggestions=[],
            digital_human={
                "enabled": False,
                "status": "reserved",
                "voice_text": "当前外部检索服务暂时不可用，请稍后重试。",
                "expression": "friendly",
                "gesture": "guide",
                "voice_style": "warm",
                "lip_sync_payload": None,
                "avatar_action_payload": None,
            },
        )

    app_payload = result.get("app_payload", {})
    return AgentChatResponse(
        status=str(app_payload.get("status") or "ok"),
        session_id=str(app_payload.get("session_id") or payload.session_id),
        answer=str(app_payload.get("answer") or result.get("answer") or ""),
        sources=list(app_payload.get("sources") or result.get("sources") or []),
        location_status=dict(app_payload.get("location_status") or result.get("location_status") or {}),
        facility_plan=app_payload.get("facility_plan"),
        route_plan=app_payload.get("route_plan"),
        weather=app_payload.get("weather"),
        decision=app_payload.get("decision")
        or result.get("decision")
        or {
            "intent": "",
            "tools": [],
            "resolved_tools": [],
            "fallback_tools": [],
            "search_mode": payload.search_mode,
            "decision_source": "",
            "notes": "",
        },
        query_analysis=app_payload.get("query_analysis") or result.get("query_analysis"),
        tool_results=list(app_payload.get("tool_results") or result.get("tool_results") or []),
        assistant_mode=str(app_payload.get("assistant_mode") or result.get("assistant_mode") or ""),
        suggestions=list(app_payload.get("suggestions") or result.get("suggestions") or []),
        digital_human=result.get("digital_human") or {
            "enabled": False,
            "status": "reserved",
            "voice_text": str(app_payload.get("answer") or result.get("answer") or ""),
            "expression": "friendly",
            "gesture": "guide",
            "voice_style": "warm",
            "lip_sync_payload": None,
            "avatar_action_payload": None,
        },
    )


@app.post("/api/v1/agent/chat/stream")
def agent_chat_stream(
    payload: AgentChatRequest,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """SSE 流式 Agent 对话端点。"""
    try:
        agent = get_tourist_agent()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Agent service is unavailable: {exc}",
        ) from exc

    location = build_agent_location_payload(
        location=payload.location,
        location_name=payload.location_name,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    current_session = get_optional_current_session(authorization, db)
    authenticated_tourist_id = None
    behavior_profile = None
    if current_session is not None:
        authenticated_tourist_id = (current_session.user.tourist_profile_id or "").strip() or None
        profile_store = getattr(agent, "profile_store", None)
        if profile_store is not None and authenticated_tourist_id:
            behavior_profile = profile_store.get(authenticated_tourist_id)

    def _sse_generator():
        try:
            yield from agent.ask_stream(
                text=payload.text,
                session_id=payload.session_id,
                tourist_id=authenticated_tourist_id,
                behavior_profile=behavior_profile,
                voice_transcript=payload.voice_transcript or None,
                image_urls=payload.image_urls,
                location=location,
                user_emotion=payload.user_emotion or None,
                search_mode=payload.search_mode,
                assistant_mode=getattr(payload, "assistant_mode", "native"),
            )
        except Exception:
            safe_location = location if isinstance(location, dict) else {}
            import json as _json

            fallback = {
                "status": "degraded",
                "session_id": payload.session_id,
                "answer": "服务暂时不可用，请稍后重试。",
                "sources": [],
                "location_status": safe_location,
                "facility_plan": None,
                "route_plan": None,
                "weather": None,
                "decision": {
                    "intent": "error",
                    "tools": [],
                    "resolved_tools": [],
                    "fallback_tools": [],
                    "search_mode": payload.search_mode,
                    "decision_source": "error",
                    "notes": "",
                },
                "query_analysis": None,
                "tool_results": [],
                "assistant_mode": "error",
                "suggestions": [],
                "digital_human": {
                    "enabled": False,
                    "status": "reserved",
                    "voice_text": "服务暂时不可用，请稍后重试。",
                    "expression": "friendly",
                    "gesture": "guide",
                    "voice_style": "warm",
                    "lip_sync_payload": None,
                    "avatar_action_payload": None,
                },
            }
            yield f"event: done\ndata: {_json.dumps(fallback, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _sse_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/v1/agent/status", response_model=AgentStatusResponse)
def agent_status() -> AgentStatusResponse:
    try:
        agent = get_tourist_agent()
        return AgentStatusResponse(**agent.get_status())
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Agent status is unavailable: {exc}",
        ) from exc
