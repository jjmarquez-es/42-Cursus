# Contributing

## Planning and communication

The shared roadmap tracks features, ownership, frontend/backend integration and validation tasks. The team coordinates through WhatsApp, Google Meet and in-person meetings at Campus 42. Product, project-management and technical responsibilities are listed in the [README](../README.md#d1-team-information).

Application account roles are separate from team responsibilities; see [permissions](permissions.md).

## Branches and reviews

- `main` contains release-ready code and documentation.
- `develop` integrates reviewed changes.
- Working branches use `feature/<name>`, `fix/<name>` or `refact/<name>`.
- Pull requests target `develop` and explain the resulting behavior, relevant decisions and checks actually performed.
- Important changes receive a teammate review. Preserve other members' working changes when switching or merging branches.

For a clean working directory:

```bash
git switch develop
git pull --ff-only
git switch -c feature/my-feature
```

Use focused commits and Conventional Commit intent, such as `feat(documents): add preview`, `fix(import): preserve rollback` or `docs: update recovery instructions`.

## Validation

Run checks appropriate to the change using the [testing guide](testing/README.md). Distinguish isolated tests from complete browser/service workflows. Record the version, inputs, outcome and relevant limitations; do not infer new results from an earlier run.

Run the application from `src/`. `make` provisions secrets and starts services without sample seeding; the backend bootstraps the configured administrator when needed. Use `make seed` explicitly to insert/update sample data in the selected environment. Routine pauses use stop/start. Clean/rebuild targets delete data and are not routine checks for a shared environment.

## Documentation maintenance

Keep guides under `docs/` alongside the application in `src/`. Update API/permissions when routes change, configuration/operations when startup or recovery changes, and design documentation when component usage changes. Keep public privacy/terms pages aligned with data flows.

Examples must use synthetic information. Do not commit credentials, private environment files, access tokens, operational data or generated reports containing such information.
