# GitHub setup and verification

The [official rules](https://housingchallenge.turnout.rocks/rules.html) require a public source repository, automated tests, and security scanning. Complete these checks on the repository and revision intended for submission.

1. Review the repository contents and history with the team before making the submission repository public.
2. In **Settings → Code security**, confirm secret scanning, push protection, and Dependabot alerts. Resolve actionable findings before submission.
3. Enable CodeQL for Python and JavaScript. This repository includes an [advanced workflow](../.github/workflows/codeql.yml). If you choose GitHub’s default setup, use it in place of the custom workflow.
4. Review the [CI workflow](../.github/workflows/ci.yml) and confirm a passing run for the submitted revision. It installs the locked model environment and verifies the model and browser data.
5. Export GitHub’s SPDX SBOM under **Insights → Dependency graph → Export SBOM**. Compare it with the [local model inventory](dependencies.cdx.json), review the license of each dependency, and record any approved exceptions in [Disclosures](DISCLOSURES.md).
6. Enable GitHub private vulnerability reporting so reviewers can contact the maintainers securely.
