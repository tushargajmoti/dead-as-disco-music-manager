const test = require("node:test");
const assert = require("node:assert/strict");

const { chooseDirectory } = require("../folder-picker.cjs");

test("returns the folder selected by the native directory dialog", async () => {
    const browserWindow = {};
    const dialog = {
        showOpenDialog: async (owner, options) => {
            assert.equal(owner, browserWindow);
            assert.deepEqual(options.properties, ["openDirectory", "createDirectory"]);
            return { canceled: false, filePaths: ["/games/ImportedSongs"] };
        },
    };

    assert.equal(
        await chooseDirectory(dialog, browserWindow),
        "/games/ImportedSongs"
    );
});

test("returns null when directory selection is canceled", async () => {
    const dialog = {
        showOpenDialog: async () => ({ canceled: true, filePaths: [] }),
    };

    assert.equal(await chooseDirectory(dialog, {}), null);
});
