// Monorepo-aware Metro config so the app can import @tnc/shared from packages/.
const { getDefaultConfig } = require("expo/metro-config");
const path = require("path");

const projectRoot = __dirname;
const workspaceRoot = path.resolve(projectRoot, "../..");

const config = getDefaultConfig(projectRoot);
config.watchFolders = [workspaceRoot];
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, "node_modules"),
  path.resolve(workspaceRoot, "node_modules"),
];

// React Native requires the exact React version it ships with (19.0.0), while the web app uses a
// newer patch. Resolve `react` from this app for every importer (including hoisted libraries such as
// @clerk/clerk-expo) so the bundle never contains two Reacts ("Invalid hook call").
const appAnchor = path.join(projectRoot, "package.json");
config.resolver.resolveRequest = (context, moduleName, platform) => {
  if (/^react(-dom)?(\/|$)/.test(moduleName)) {
    return context.resolveRequest({ ...context, originModulePath: appAnchor }, moduleName, platform);
  }
  return context.resolveRequest(context, moduleName, platform);
};

module.exports = config;
