python := env_var_or_default("PYTHON", "python3")
export BASE_PATH := env_var_or_default("BASE_PATH", "/")

# Build the bilingual site and downloads.
build:
    {{quote(python)}} -B scripts/site.py build

# Check the generated site and downloads.
check:
    {{quote(python)}} -B -m unittest discover -s scripts
    {{quote(python)}} -B scripts/site.py check

# Execute the generated navigation, tracking and redirect JavaScript with no network.
check-javascript:
    node --test scripts/test_metrica.js scripts/test_navigation.js

# Compare the checked root site with independent clean builds and input changes.
reproducibility:
    {{quote(python)}} -B -m scripts.check_reproducibility
