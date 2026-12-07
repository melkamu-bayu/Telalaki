import java.util.Properties

plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "et.telalaki.customer"
    // At least 37: permission_handler_android requires it. Only the compile-time API level;
    // targetSdk (runtime behaviour) and minSdk (supported devices) are unchanged.
    compileSdk = maxOf(flutter.compileSdkVersion, 37)

    // The release-only "lint vital" pass crashes inside image_picker_android (an internal lint
    // failure, not a finding). Dart code is checked by `flutter analyze` in CI. Re-enable when
    // the plugin or the Android Gradle plugin fixes it.
    lint {
        checkReleaseBuilds = false
    }
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "et.telalaki.customer"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

    // Release signing (DOC-20 §12). The upload key never enters the repository: it comes from
    // android/key.properties (git-ignored) or, in CI, from TELALAKI_UPLOAD_* environment
    // variables filled from the secret store. Without a key a release build fails, unless
    // TELALAKI_ALLOW_DEBUG_SIGNING=true is set for a local device-test build (never uploadable
    // to Play: debug-signed).
    val keyProps = Properties().apply {
        val f = rootProject.file("key.properties")
        if (f.exists()) f.inputStream().use { load(it) }
    }
    fun signing(name: String, env: String): String? =
        keyProps.getProperty(name) ?: System.getenv(env)
    val storeFilePath = signing("storeFile", "TELALAKI_UPLOAD_KEYSTORE")
    val allowDebug = System.getenv("TELALAKI_ALLOW_DEBUG_SIGNING") == "true"

    signingConfigs {
        if (storeFilePath != null) {
            create("upload") {
                storeFile = file(storeFilePath)
                storePassword = signing("storePassword", "TELALAKI_UPLOAD_STORE_PASSWORD")
                keyAlias = signing("keyAlias", "TELALAKI_UPLOAD_KEY_ALIAS")
                keyPassword = signing("keyPassword", "TELALAKI_UPLOAD_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            signingConfig = when {
                storeFilePath != null -> signingConfigs.getByName("upload")
                allowDebug -> signingConfigs.getByName("debug")
                else -> null
            }
        }
    }
}

val releaseSigningReady =
    rootProject.file("key.properties").exists() ||
        System.getenv("TELALAKI_UPLOAD_KEYSTORE") != null ||
        System.getenv("TELALAKI_ALLOW_DEBUG_SIGNING") == "true"

gradle.taskGraph.whenReady {
    val releaseTask = allTasks.any { it.project == project && it.name.contains("Release") }
    if (releaseTask && !releaseSigningReady) {
        throw GradleException(
            "No upload key: add android/key.properties or TELALAKI_UPLOAD_* variables " +
                "(or TELALAKI_ALLOW_DEBUG_SIGNING=true for a local device-test build).",
        )
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}
