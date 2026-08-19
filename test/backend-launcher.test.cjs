const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("path");

const {
    getDevelopmentPythonPath,
    prependToPath,
} = require("../backend-launcher.cjs");

test("resolves the virtualenv Python executable on Windows", () => {
    const projectRoot = path.resolve("project");

    assert.equal(
        getDevelopmentPythonPath(projectRoot, "win32"),
        path.join(projectRoot, ".venv", "Scripts", "python.exe")
    );
});

test("resolves the virtualenv Python executable on Linux", () => {
    const projectRoot = path.resolve("project");

    assert.equal(
        getDevelopmentPythonPath(projectRoot, "linux"),
        path.join(projectRoot, ".venv", "bin", "python")
    );
});

test("prepends a directory with the supplied platform delimiter", () => {
    assert.equal(prependToPath("runtime", "existing", ":"), "runtime:existing");
    assert.equal(prependToPath("runtime", "existing", ";"), "runtime;existing");
});

test("does not leave a trailing delimiter when PATH is empty", () => {
    assert.equal(prependToPath("runtime", "", ":"), "runtime");
});
