# Notepad–Notion Bridge

> 급하게 기록할 때는 Notion보다 메모장을 먼저 열게 되지 않나요?
>
> 정신없이 쌓아둔 메모를 나중에 하나씩 Notion으로 옮기고 분류하는 일은 생각보다 번거롭습니다.
>
> **이제 단축키 하나로, 기록하는 습관은 그대로 유지하면서 메모를 체계적으로 정리해 보세요.**

**From a quick Windows Notepad scratch note to an organized Notion inbox, with one keyboard shortcut.**

[한국어 문서](README.ko.md) · [Security](SECURITY.md) · [License](LICENSE)

![Platform](https://img.shields.io/badge/platform-Windows%2011-0078D4)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

Notepad is fast; organizing notes in a database is slower. Notepad–Notion Bridge keeps the quick capture workflow and lets you choose when to transfer a note. It does not automatically sync or scan your documents.

## How it works

```mermaid
flowchart LR
    A[Windows Notepad] -->|Ctrl+Alt+N or M| B[Local capture]
    B --> C[Keyword classification]
    C --> D[Editable preview]
    D --> E{Manually save?}
    E -->|Yes| F[Notion REST API]
    E -->|Cancel| G[Nothing sent]
```

| Shortcut | Action |
| :--- | :--- |
| `Ctrl + Alt + N` | Capture only selected text |
| `Ctrl + Alt + M` | Capture the active editor's entire document |

### Features

- **Manual capture:** only Windows Notepad, only when you press a shortcut.
- **Local classification:** keyword-based suggestions for Projects, University, Career, Knowledge, Ideas, Finance, Daily, Archive and Inbox; Korean and English keywords supported.
- **Preview:** edit the title, category and text before saving.
- **Existing Notion database:** discovers the actual properties and category options; creates entries, not new schemas.
- **Compatibility mode:** optional automatic Ctrl+C for Notepad builds where UI Automation does not expose text; restores supported clipboard formats, asks before replacing others.
- **Privacy-conscious:** no background scanning, analytics, LLM/API classification service or plaintext token storage. Windows DPAPI protects the Notion token.
- **Duplicate warning:** warns if the same content was already saved through this installation.

## Quick start

**Requirements:** Windows 11, [Python 3.10+](https://www.python.org/downloads/windows/) with Tkinter, an existing Notion database and permission to connect a Notion integration. No pip dependencies.

1. Download the repository as a ZIP (Code → Download ZIP), extract it, and double-click **Start.cmd**.
2. Create a Notion database (e.g. `Inbox`) or choose an existing one. A title property is required; category and other properties are optional.

   | Suggested property | Type | Example values |
   | --- | --- | --- |
   | Name | Title | Note title |
   | Category | Select | Projects, University, Career, Knowledge, Ideas, Finance, Daily, Archive, Inbox |
   | Status | Status / Select | Inbox, Classified |
   | Source | Text | Windows Notepad |
   | Date | Date | Capture time |
   | Tags | Multi-select | Project aliases |

3. In the [Notion Developer Portal](https://app.notion.com/developers/connections), create an internal API-token connection with **Read content** and **Insert content** enabled. Grant access to only the target database. See [Notion's internal connection documentation](https://developers.notion.com/guides/connections-and-tokens/internal-connections).
4. In the app, click **Notion 연결 / Connect**. Paste your database URL (or data source ID), then paste your token into the masked local prompt. Never commit or send a token in chat.
5. Minimize the app. In Notepad, select a **non-sensitive** sample note and press Ctrl+Alt+N.
6. Review the suggested category and title, then select **Notion에 등록 / Save**. The new entry should appear in your database.

The current app UI is Korean with bilingual main controls. All notes are kept in their original language.

## Customize classification

Copy `rules.example.json` to `rules.local.json` in the app folder. Add keywords for a supported category and aliases for your projects, then restart the app. Local overrides are intentionally excluded from Git.

```json
{
  "categories": {
    "project": ["release checklist", "sprint planning"],
    "knowledge": ["learning log"]
  },
  "projects": {
    "Example Project": ["example project", "sample project"]
  }
}
```

The project aliases are included in the page metadata and mapped to already-existing Notion tag options when available. The app never creates tag options or changes a database schema.

## Troubleshooting

- **Notepad cannot expose selected text:** enable the main window's Ctrl+C compatibility checkbox and retry with a non-sensitive note. If still unavailable, use Ctrl+C yourself and the app's Paste button.
- **Notion HTTP 404:** check that the entered link is the actual database and that the connection has access.
- **Notion HTTP 401 / 403:** re-check the token and Read/Insert capability.
- **Repeated shortcut / no response:** make sure the app is running, only one instance is open, and no other program has reserved the same shortcuts.
- **Uncertain save / timeout:** check the database before retrying; duplicate detection is local and cannot detect every existing Notion entry.
- **Clipboard compatibility:** the previous clipboard may be replaced only if you explicitly permit it when it cannot be safely restored. Windows clipboard history/sync can retain captured text. Never use it for secrets.

## Development

The code uses the Python standard library, Tkinter, Windows APIs via ctypes, and a bundled PowerShell UI Automation helper.

```bash
python -m unittest discover -v
```

The tests cover classification, private-pattern checks, database schema mapping, API payload construction, local duplicates and mocked Windows clipboard capture. Windows UI automation is not exercised in the headless test suite.

> This tool is intended for ordinary notes. Pattern-based detection is not a guarantee that text is safe to upload. Do not send passwords, credentials, or other confidential information to Notion using this app.

## Contributing

Bug reports and small PRs are welcome. Please include a reproducible example with fake data, Windows version and Python version. Don't include actual Notion tokens, private notes or database IDs. For security-related issues, see [SECURITY.md](SECURITY.md).

Licensed under the [MIT License](LICENSE). Not affiliated with Microsoft or Notion.
