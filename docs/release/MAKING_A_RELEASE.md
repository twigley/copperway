# Making a release

Status: current, 2026-12-31. For developers.

GitHub builds the ZIP file, so nothing from a developer's own computer ends up in it. The workflow
[`package.yml`](../../.github/workflows/package.yml) does four things:

1. It builds the search core for Windows and for Linux, and checks that both match the source code.
2. It makes `copperway.zip` from the commit, and adds the two compiled files and the licence texts of the Rust packages inside them.
3. It installs that ZIP on a fresh Windows machine and a fresh Linux machine, neither with a graphics card.
4. On both, it routes the sample board and runs `copperway verify --strict`.

It doesn't publish anything.

## Steps

1. Make a branch called `release-` and the version, such as `release-0.1.1`. Set `version` in `pyproject.toml` and update the
   [release notes](RELEASE_NOTES.md).
2. Push the branch, and wait until both `package` and `tests` are green.
3. Download the ZIP: `gh run download RUN --name copperway-zip`.
4. Try that ZIP on a computer with an Nvidia card, because GitHub's machines don't have one.
5. Ideally, ask someone to do the [clean-PC test](CLEAN_PC_TEST.md) with it.
6. Ask the owner. Then publish the ZIP you tested, and merge the branch into `main`:

   ```bash
   gh release create v0.1.1 copperway.zip copperway.zip.sha256 --target COMMIT --title "Copperway 0.1.1" --notes-file docs/release/RELEASE_NOTES.md
   ```

Keep the file name `copperway.zip`. The download links in the README and the guides depend on it. Don't mark the release as a pre-release, or those
links won't find it.
