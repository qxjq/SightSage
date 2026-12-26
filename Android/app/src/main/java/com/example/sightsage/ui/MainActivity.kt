package com.example.sightsage.ui

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.lifecycle.ViewModelProvider
import com.example.sightsage.SightSageApplication
import com.example.sightsage.presentation.AppViewModel
import com.example.sightsage.presentation.AppViewModelFactory
import com.example.sightsage.ui.app.SightSageApp

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            requestPermissions(
                arrayOf(Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_SCAN),
                1001,
            )
        }
        enableEdgeToEdge()
        val container = (application as SightSageApplication).appContainer
        val vm = ViewModelProvider(this, AppViewModelFactory(container))[AppViewModel::class.java]
        setContent {
            SightSageApp(viewModel = vm)
        }
    }
}
