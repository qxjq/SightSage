package com.example.sightsage

import android.app.Application
import com.amap.api.location.AMapLocationClient
import com.amap.api.maps.MapsInitializer
import com.example.sightsage.di.AppContainer

class SightSageApplication : Application() {
    val appContainer: AppContainer by lazy { AppContainer(this) }

    override fun onCreate() {
        super.onCreate()
        runCatching {
            MapsInitializer.updatePrivacyShow(this, true, true)
            MapsInitializer.updatePrivacyAgree(this, true)
            MapsInitializer.initialize(this)
        }.onFailure {
            android.util.Log.e("SightSageApp", "Amap maps init failed", it)
        }
        runCatching {
            AMapLocationClient.updatePrivacyShow(this, true, true)
            AMapLocationClient.updatePrivacyAgree(this, true)
        }.onFailure {
            android.util.Log.e("SightSageApp", "Amap location privacy init failed", it)
        }
    }
}
