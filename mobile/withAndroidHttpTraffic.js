const { withAndroidManifest } = require("@expo/config-plugins");

module.exports = function withAndroidHttpTraffic(config) {
  return withAndroidManifest(config, (config) => {
    const applications = config.modResults.manifest.application;
    const application = applications && applications[0];
    if (!application) {
      throw new Error("Android manifest is missing its application element.");
    }

    application.$["android:usesCleartextTraffic"] = "true";
    return config;
  });
};
