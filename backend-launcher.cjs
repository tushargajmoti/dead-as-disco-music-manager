const path = require("path");

function getDevelopmentPythonPath(projectRoot, platform = process.platform) {
    return platform === "win32"
        ? path.join(projectRoot, ".venv", "Scripts", "python.exe")
        : path.join(projectRoot, ".venv", "bin", "python");
}

function prependToPath(directory, currentPath = "", delimiter = path.delimiter) {
    return currentPath
        ? `${directory}${delimiter}${currentPath}`
        : directory;
}

module.exports = {
    getDevelopmentPythonPath,
    prependToPath,
};
