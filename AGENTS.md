# Research worktree

Own src/megumi_benchmark and its tests here. Keep handoff evidence immutable under suites/handoff_qa. Consume an approved SDK wheel only. Never import a sibling repository or patch installed modules. Upgrade the wheel, hashes and tests together. Keep all live credentials outside Git. Allocate independent run directories and do not run paid models for verification. Use the install and test sequence in README.md.

Run python -I bootstrap.py once before installation. All vendor files except an explicit lock manifest are ignored. Never commit generated SDK files or import another checkout. Recheck with python -I bootstrap.py --offline. Use a dedicated worktree and environment per agent.

Use only public SDK imports. Upgrade the SDK pin independently of the frozen reference inputs. Regenerate engine.lock.json from the verified wheel and recheck the QA suite offline.
