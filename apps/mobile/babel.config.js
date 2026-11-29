const path = require("path");

// In this npm-workspaces monorepo, expo-router is installed under apps/mobile/node_modules (it is
// grouped with the app's pinned React 19.0.0), while babel-preset-expo is hoisted to the repo root.
// The preset only enables its expo-router plugin when it can resolve expo-router from its own
// location, so add that plugin explicitly whenever the preset cannot see it.
function presetCanSeeExpoRouter() {
  try {
    require.resolve("expo-router", { paths: [path.dirname(require.resolve("babel-preset-expo"))] });
    return true;
  } catch {
    return false;
  }
}

module.exports = function (api) {
  api.cache(true);
  const plugins = presetCanSeeExpoRouter()
    ? []
    : [require("babel-preset-expo/build/expo-router-plugin").expoRouterBabelPlugin];
  return { presets: ["babel-preset-expo"], plugins };
};
