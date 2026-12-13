# winget packaging for RedPilot

> **Status: template.** `winget install` needs a packaged **`.exe`/`.msi`** published
> as a GitHub Release asset and a manifest merged into
> [microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs). RedPilot is a
> PyPI package, so a pip package **cannot** be winget-installed directly — you first
> ship a standalone binary, then submit these manifests.
>
> Until that's done, the working Windows installers are **pipx**, **pip**, and the
> PowerShell one-liner (`irm https://redpilot.itgg.space/install.ps1 | iex`).

## 1. Build a standalone Windows binary (on Windows, or Windows CI)

```powershell
pip install pyinstaller "redpilot[ai]"
pyinstaller --onefile --name redpilot --collect-all redpilot `
  -c "$(python -c 'import redpilot,os;print(os.path.join(os.path.dirname(redpilot.__file__),""cli"",""main.py""))')"
# -> dist/redpilot.exe
```

Attach `redpilot.exe` (or a built `.msi`) to the GitHub Release for the tag (e.g. `v2.1.0`).

## 2. Fill in the manifests

Edit the three files in `manifests/` and replace every `__PLACEHOLDER__`:

- `InstallerUrl` → the Release asset URL
  (`https://github.com/geevarghesekthomas84-sys/redpilot/releases/download/v2.1.0/redpilot.exe`)
- `InstallerSha256` → `(Get-FileHash .\redpilot.exe -Algorithm SHA256).Hash`
- `PackageVersion` → the release version
- Publisher / author / support fields

Validate locally:

```powershell
winget install --manifest .\manifests\
winget validate --manifest .\manifests\
```

## 3. Submit to winget-pkgs

Easiest is [wingetcreate](https://github.com/microsoft/winget-create):

```powershell
winget install wingetcreate
wingetcreate update RedPilot.RedPilot -u <InstallerUrl> -v 2.1.0 --submit
```

Once merged, users can run:

```powershell
winget install RedPilot.RedPilot
```
