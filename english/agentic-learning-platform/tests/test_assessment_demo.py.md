# Assessment demo setup tests

Tests create a disposable demo directory, check that the account and material files are private and cover the seeded objectives, and verify that an existing directory is not overwritten. A second test starts the actual Assessment runtime factory with those files, checks health, signs in with the generated demo account and starts a goal preview. It uses a non-running model URL and does not test model-backed assessment generation.

An additional synthetic-model test exercises sign-in, curriculum publication, preparation, grading, successor availability and replay through the actual runtime factory and authenticated API.
