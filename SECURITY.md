# Safety and security

PlaceSentry is a local static checker. It makes no automatic network requests,
does not execute the scripts embedded in input models, and does not publish
or modify Roblox projects. It is not an engine, a malicious-file sandbox, or
a security audit. Binary input goes through a compatible Lune executable
explicitly selected by the user; trust that executable and scan authorized
files only. Do not commit private place files, generated reports containing
private instance names, access credentials, or personal data.

Report suspected parser/HTML injection flaws with a minimal synthetic
reproduction. Do not probe unrelated systems or upload sensitive examples.
Use the host's private vulnerability reporting feature if enabled; for
ordinary crashes and false findings, use the public issue template.
