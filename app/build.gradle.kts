plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val gitCommit = providers.exec {
    workingDir(rootProject.projectDir)
    commandLine("git", "rev-parse", "HEAD")
    isIgnoreExitValue = true
}.standardOutput.asText.get().trim().take(7).ifEmpty { "unknown" }

val gitDirty = providers.exec {
    workingDir(rootProject.projectDir)
    commandLine("git", "status", "--porcelain")
    isIgnoreExitValue = true
}.standardOutput.asText.get().isNotBlank()

val origin = providers.exec {
    commandLine("git", "remote", "get-url", "origin")
}.standardOutput.asText.get().trim()
val updateRepository = origin.removePrefix("git@github.com:")
    .removePrefix("https://github.com/").removeSuffix(".git")
require(updateRepository.matches(Regex("[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")))

android {
    namespace = "dev.stone.pinshot"
    compileSdk = 36

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    defaultConfig {
        buildConfigField("String", "UPDATE_REPOSITORY", "\"$updateRepository\"")
        applicationId = "dev.stone.pinshot"
        minSdk = 30
        targetSdk = 36
        versionCode = 1003
        versionName = "1.1.0"
        buildConfigField("String", "GIT_COMMIT", "\"$gitCommit\"")
    }

    buildFeatures {
        buildConfig = true
    }

    buildTypes {
        getByName("debug") {
            buildConfigField("boolean", "GIT_DIRTY", gitDirty.toString())
        }
        getByName("release") {
            buildConfigField("boolean", "GIT_DIRTY", "false")
        }
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
}
