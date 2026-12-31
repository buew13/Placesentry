# Maintaining PlaceSentry

For a normal bug report, ask for the smallest synthetic reproduction and
the expected output. Keep the rule's scope narrow. Add the failing case to
the tests before changing the implementation.

A release should include:

1. A summary of the user-facing differences, compatibility changes and tests.
2. A version update in the CLI and package metadata.
3. Passing unit and CLI tests, the synthetic stress cases, and a clean wheel
   install. Check optional binary conversion when changing the projection.
4. A regenerated demo report. Never include reports from private projects.
5. A reviewed release commit or tag with the real publication date.

Project ownership and contribution history should reflect what actually
happened. The initial code and tests were developed with AI assistance under
the project owner's direction. A maintainer can review this work, decide what
to release and take responsibility for subsequent changes. Do not invent
commits, contributors, usage, or affiliation.

Future issues: portable Studio-export fixture, improved GUI transforms,
and a local Studio plugin to simplify exports.
