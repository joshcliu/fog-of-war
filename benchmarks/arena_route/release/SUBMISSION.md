# Fogitos arena submission

Open the [MIT Fog of War arena](https://www.mit.edu/~6.7980/fow/) and select **Submit a bot**. Sign in with the Fogitos team token from the course email titled **[6.7980] Fog of War registration**. An instructor-provided team link can also sign you in. Keep either credential in the arena tab.

1. Confirm that the submission form names **Fogitos**. Choose the release ZIP from `dist/`. For RC17 as White and submitted v13 as Black, use `fogitos-v14-white-rc17-black-v13.zip`. The standalone RC17 archive plays RC17 on both sides.
2. Leave automatic activation checked to make the new version the active bot after validation. Upload the ZIP once and open **Build & test logs** on that submission.
3. Check that the build and both validation games pass, then verify the active version for Fogitos. Save the assigned arena version and archive SHA-256 with the release evidence. Already scheduled games can still show the previous version.

The arena expects `run.sh` at the archive root. This release also includes `build.sh`, model weights, Linux executables, and a checksum manifest. The course limits are 128 MiB compressed and 512 MiB expanded. Reopening the team link can restore sign-in after a page reload. [Course starter instructions](https://www.mit.edu/~6.7980/fow/starter/README.md)
