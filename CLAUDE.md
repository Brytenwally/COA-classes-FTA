# Rules

- Always apply changes to the main branch of everything (`main` here). No extra branches, no pull requests.
- azerothcore-wotlk-coa is read-only: read it as the source of the CoA classes, never push to it.
- Core changes go into AzerothCore_FTA; class code goes here.
- Never commit client files (MPQ, client DBC, BLP and so on) or secrets.
- Port only the 21 CoA classes (IDs 12 to 32). CoA's Hero class (ID 10) is not used on FTA: skip its code and data.
