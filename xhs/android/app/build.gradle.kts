import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val versionFile = rootProject.file("version.properties")
val versionProps = Properties().apply {
    versionFile.inputStream().use { load(it) }
}
val appVersionCode = versionProps.getProperty("versionCode").toInt()
val appVersionName = versionProps.getProperty("versionName")

android {
    namespace = "com.shequn.quicksave"
    compileSdk = 35
    buildToolsVersion = "35.0.0"

    defaultConfig {
        applicationId = "com.shequn.quicksave"
        minSdk = 26
        targetSdk = 35
        versionCode = appVersionCode
        versionName = appVersionName
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    packaging {
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.12.01"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")

    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.navigation:navigation-compose:2.8.5")

    implementation("io.coil-kt:coil-compose:2.7.0")

    implementation("com.squareup.retrofit2:retrofit:2.11.0")
    implementation("com.squareup.retrofit2:converter-gson:2.11.0")
    implementation("com.squareup.okhttp3:logging-interceptor:4.12.0")
    implementation("androidx.datastore:datastore-preferences:1.1.1")

    debugImplementation("androidx.compose.ui:ui-tooling")
}


tasks.register("bumpVersion") {
    doLast {
        val props = Properties()
        versionFile.inputStream().use { props.load(it) }
        val code = props.getProperty("versionCode").toInt()
        val name = props.getProperty("versionName")
        val parts = name.split(".")
        val nextName = if (parts.size >= 3) {
            parts.dropLast(1).joinToString(".") + "." + (parts.last().toInt() + 1)
        } else {
            "$name.1"
        }
        props.setProperty("versionCode", (code + 1).toString())
        props.setProperty("versionName", nextName)
        versionFile.outputStream().use { props.store(it, "Auto incremented by Gradle") }
    }
}

tasks.matching { it.name == "preBuild" }.configureEach {
    dependsOn("bumpVersion")
}
