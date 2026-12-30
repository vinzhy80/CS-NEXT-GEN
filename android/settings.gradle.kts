pluginManagement {
    repositories {
        // Official repositories first: third-party mirrors can return 502 and
        // block AndroidX resolution even when Google Maven is reachable.
        google()
        mavenCentral()
        gradlePluginPortal()
        maven { url = uri("https://maven-central.storage-download.googleapis.com/maven2") }
        maven { url = uri("https://repo.huaweicloud.com/repository/maven") }
        maven { url = uri("https://maven.aliyun.com/repository/central") }
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        maven { url = uri("https://maven-central.storage-download.googleapis.com/maven2") }
        maven { url = uri("https://repo.huaweicloud.com/repository/maven") }
        maven { url = uri("https://maven.aliyun.com/repository/central") }
    }
}

rootProject.name = "ContentStudio"
include(":app")
