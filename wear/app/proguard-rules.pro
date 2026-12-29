# Keep kotlinx.serialization DTOs safe when shrinking release builds
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.AnnotationsKt
-keepclassmembers class kotlinx.serialization.json.** { *** Companion; }
-keep,includedescriptorclasses class com.cleo.wear.data.model.**$$serializer { *; }
-keepclassmembers class com.cleo.wear.data.model.** {
    *** Companion;
}
