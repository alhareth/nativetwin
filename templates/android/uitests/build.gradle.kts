plugins {
    alias(libs.plugins.android.test)
}

android {
    namespace = "{{PACKAGE}}.uitests"
    compileSdk {
        version = {{COMPILE_SDK}}
    }

    defaultConfig {
        minSdk = {{MIN_SDK}}
        targetSdk = {{TARGET_SDK}}
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    targetProjectPath = ":app"
    experimentalProperties["android.experimental.self-instrumenting"] = true

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_{{JVM_TARGET}}
        targetCompatibility = JavaVersion.VERSION_{{JVM_TARGET}}
    }
}

dependencies {
    implementation(libs.androidx.test.ext.junit)
    implementation(libs.androidx.test.runner)
    implementation(libs.androidx.uiautomator)
}
