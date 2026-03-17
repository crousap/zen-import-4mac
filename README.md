# zen-import-4mac

Import Arc Browser spaces, folders, and pinned tabs into [Zen Browser](https://zen-browser.app/) on macOS.

Reads a Netscape-format HTML bookmarks file and merges everything into Zen's session files (`zen-sessions.jsonlz4` and `recovery.jsonlz4`), preserving existing data.

## Getting the HTML file

Use [arc-export](https://github.com/ivnvxd/arc-export) to extract your Arc pinned tabs into an HTML bookmarks file:

```sh
git clone https://github.com/ivnvxd/arc-export.git
cd arc-export
python3 main.py -o bookmarks.html
```

### Expected HTML structure

The converter expects standard Netscape bookmark format. Top-level `<H3>` folders become Zen **spaces**. Nested `<H3>` folders become **tab groups**. `<A>` links become **pinned tabs**.

```html
<!DOCTYPE NETSCAPE-Bookmark-file-1>
<TITLE>Bookmarks</TITLE>
<H1>Bookmarks</H1>
<DL>
  <DT><H3>Space Name</H3>
  <DL>
    <DT><A HREF="https://example.com">Tab Title</A>
    <DT><H3>Folder Name</H3>
    <DL>
      <DT><A HREF="https://example.com/nested">Nested Tab</A>
    </DL>
  </DL>
</DL>
```

## Usage

**Prerequisites:** Python 3.10+, `lz4` package.

```sh
pip install lz4
```

**Close Zen Browser before running.**

```sh
python3 convert.py -i bookmarks.html
```

The script auto-detects your Zen profile. Output files are written to the current directory. Then copy them into your profile:

```sh
cp zen-sessions.jsonlz4 ~/Library/Application\ Support/zen/Profiles/<your-profile>/
cp recovery.jsonlz4 ~/Library/Application\ Support/zen/Profiles/<your-profile>/sessionstore-backups/
```

The script prints the exact `cp` commands with resolved paths after conversion.

### Options

| Flag | Description |
|---|---|
| `-i`, `--input` | Path to HTML bookmarks file (required) |
| `-p`, `--profile` | Zen profile directory (auto-detected if omitted) |
| `-o`, `--output-dir` | Output directory (default: `.`) |
| `--json` | Also dump readable JSON for inspection |

## License

MIT
