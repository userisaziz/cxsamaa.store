// Resolve babel-preset-expo from this app's own node_modules, not the monorepo root.
module.exports = function (api) {
  api.cache(true);
  return { presets: [require.resolve("babel-preset-expo")] };
};
