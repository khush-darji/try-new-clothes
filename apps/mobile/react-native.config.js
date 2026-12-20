// @clerk/expo ships a native Android library (Compose, navigation3) that needs Android Gradle
// plugin 8.9.1+, but Expo SDK 53 builds with 8.8.2. We only use Clerk's JS API (the native views
// are optional at runtime), so keep it out of Android autolinking. Revisit after the SDK upgrade.
module.exports = {
  dependencies: {
    "@clerk/expo": { platforms: { android: null } },
  },
};
