plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// The shipped app remains ARM64-only. x86_64 is opt-in for cloud emulator acceptance.
val enableX86_64EmulatorAbi =
    providers.gradleProperty("contentStudioEnableX86_64EmulatorAbi").orNull == "true"

android {
    namespace = "com.contentstudio.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.contentstudio.app"
        minSdk = 24
        // targetSdk 28 diperlukan agar binary Linux di $PREFIX/bin dapat dieksekusi
        // tanpa terblokir oleh kebijakan SELinux W^X pada Android 10+ (sama seperti Termux & AnyClaw).
        targetSdk = 28
        versionCode = 2
        versionName = "2.0.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        testInstrumentationRunnerArguments["clearPackageData"] = "false"

        ndk {
            abiFilters += if (enableX86_64EmulatorAbi) {
                listOf("arm64-v8a", "x86_64")
            } else {
                listOf("arm64-v8a")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
        debug {
            isDebuggable = true
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    testOptions {
        execution = "ANDROIDX_TEST_ORCHESTRATOR"
    }

    buildFeatures {
        compose = true
    }

    composeOptions {
        kotlinCompilerExtensionVersion = "1.5.14"
    }

    packaging {
        jniLibs {
            useLegacyPackaging = true
        }
        resources {
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }

    androidResources {
        noCompress += listOf("zip", "tar.gz")
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.4")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.4")
    implementation("androidx.activity:activity-compose:1.9.1")

    implementation(platform("androidx.compose:compose-bom:2024.06.00"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    // Android-native composition preview/export spike (Apache-2.0).
    implementation("androidx.media3:media3-common:1.4.1")
    implementation("androidx.media3:media3-effect:1.4.1")
    implementation("androidx.media3:media3-transformer:1.4.1")
    implementation("androidx.media3:media3-ui:1.4.1")
    // UniFFI-generated Kotlin bindings for the Concat native editing engine.
    implementation("net.java.dev.jna:jna:5.15.0@aar")
    implementation("androidx.compose.material:material-icons-extended")

    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    implementation("io.coil-kt:coil-compose:2.6.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")

    androidTestImplementation("androidx.test:runner:1.6.2")
    androidTestImplementation("androidx.test:rules:1.6.1")
    androidTestImplementation("androidx.test.ext:junit:1.2.1")
    androidTestImplementation("androidx.test:core-ktx:1.6.1")
    androidTestImplementation("androidx.compose.ui:ui-test-junit4:1.6.8")
    debugImplementation("androidx.compose.ui:ui-test-manifest:1.6.8")
    androidTestUtil("androidx.test:orchestrator:1.4.1")
}

tasks.register<Exec>("syncStudioCore") {
    workingDir(file("${rootProject.projectDir}/.."))
    commandLine("sh", "scripts/sync-studio-core.sh")
}

tasks.register<Exec>("downloadBootstrap") {
    workingDir(file("${rootProject.projectDir}/.."))
    commandLine("bash", "android/scripts/download-bootstrap.sh", "aarch64")
}

// Source-only CI and IDE sync do not need to download/extract the ARM64 runtime bundle.
val skipRuntimeAssetPreparation =
    providers.gradleProperty("contentStudioSkipRuntimeAssetPreparation").orNull == "true"

tasks.matching { it.name == "preBuild" }.configureEach {
    if (!skipRuntimeAssetPreparation) {
        dependsOn("syncStudioCore", "downloadBootstrap")
    }
}
