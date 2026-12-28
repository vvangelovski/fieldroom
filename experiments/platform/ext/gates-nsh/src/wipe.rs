//! Removes the store of `android-native-keyring-store`, for when the library can't open it any more.
//!
//! The library deletes only what it can still read. If the file is damaged, or gone while its key is still
//! there, it refuses to open, to create and to delete. Only the app's own store is removed here.

use nsh::{
    jni::{
        JNIEnv,
        errors::Result,
        objects::{JObject, JValue},
    },
    with_env,
};

/// The name that the library gives its default store: of the file, and of the key.
const STORE: &str = "keyring-default";

pub fn wipe() -> std::result::Result<(), String> {
    with_env(remove).map_err(|error| error.to_string())
}

/// The file first. If the app dies before the key is gone, the next start ends up here again.
fn remove(env: &mut JNIEnv<'_>) -> Result<()> {
    let name = env.new_string(STORE)?;
    let app = env
        .call_static_method(
            "android/app/ActivityThread",
            "currentApplication",
            "()Landroid/app/Application;",
            &[],
        )?
        .l()?;
    env.call_method(
        &app,
        "deleteSharedPreferences",
        "(Ljava/lang/String;)Z",
        &[JValue::Object(&name)],
    )?;
    let provider = env.new_string("AndroidKeyStore")?;
    let keys = env
        .call_static_method(
            "java/security/KeyStore",
            "getInstance",
            "(Ljava/lang/String;)Ljava/security/KeyStore;",
            &[JValue::Object(&provider)],
        )?
        .l()?;
    env.call_method(
        &keys,
        "load",
        "(Ljava/security/KeyStore$LoadStoreParameter;)V",
        &[JValue::Object(&JObject::null())],
    )?;
    env.call_method(
        &keys,
        "deleteEntry",
        "(Ljava/lang/String;)V",
        &[JValue::Object(&name)],
    )?;
    Ok(())
}
