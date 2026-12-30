# Security & privacy

This project is designed for manual capture of ordinary notes, not for storing secrets.

- Never add API tokens, passwords, private keys, personal identifiers, or confidential records to issue reports or commits.
- The Notion token is stored locally using Windows DPAPI. Only share the target Notion database with the integration, using Read and Insert capabilities.
- Clipboard compatibility mode may retain copied text in Windows clipboard history or cloud sync. It is explicitly opt-in and should never be used for sensitive notes.
- Secret detection is heuristic; false positives and missed secrets are possible. Always review selected text before sending.
- No background document scanning or analytics. The note is sent to Notion only with an explicit click.
- Report a vulnerability privately through GitHub's private vulnerability reporting if enabled, without including any real secrets. Otherwise open an issue with a non-sensitive summary and request a private channel.
