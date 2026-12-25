# Standardized Python ML Virtual Environment — Learnings & Command Reference

This guide covers setting up a standardized Python 3 virtual environment with essential machine learning libraries and generating a pinned `requirements.txt` file on the `controlplane` host.

## Requirements

* **Host:** `controlplane`
* **Working Directory:** `/root/code/`
* **Virtual Environment:** `/root/code/ml-env` (created with `python3`)
* **Required Libraries:** `numpy`, `pandas`, `scikit-learn`, and `matplotlib`
* **Dependency Snapshot:** `/root/code/requirements.txt` containing exact pinned versions (`name==version` via `pip freeze`)

## Step-by-Step Commands

### 1. Create the Directory and Virtual Environment

```bash
mkdir -p /root/code
python3 -m venv /root/code/ml-env
```

*(Note: On Debian/Ubuntu systems where `venv` is packaged separately, run `apt-get update && apt-get install -y python3-venv` if `python3 -m venv` reports a missing `ensurepip` or `venv` module.)*

### 2. Upgrade `pip` and Install ML Libraries

```bash
/root/code/ml-env/bin/pip install --upgrade pip
/root/code/ml-env/bin/pip install numpy pandas scikit-learn matplotlib
```

### 3. Generate Pinned `requirements.txt`

```bash
/root/code/ml-env/bin/pip freeze > /root/code/requirements.txt
```

### 4. Verify Environment, Imports, and `requirements.txt`

```bash
ls -la /root/code/ml-env /root/code/requirements.txt
cat /root/code/requirements.txt
/root/code/ml-env/bin/python -c "import numpy, pandas, sklearn, matplotlib; print('All ML libraries imported successfully')"
```

## Key Takeaways

* **Direct Binary Invocation (`/path/to/venv/bin/...`):** Calling `/root/code/ml-env/bin/pip` and `/root/code/ml-env/bin/python` executes commands directly inside the virtual environment without needing `source activate`, making shell scripts and automation predictable and isolated from system Python packages.
* **Reproducible Environments with `pip freeze`:** Unlike `pip list`, `pip freeze` outputs every installed package—including transitive dependencies like `scipy` and `joblib`—in exact `name==version` format so data science teams can recreate identical environments reliably.
* **Import Name vs. Package Name:** While the PyPI package installed via `pip` is `scikit-learn`, its Python import namespace is `sklearn`.