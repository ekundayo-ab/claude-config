import os

if os.environ.get("COV_SUB_RC"):
    import coverage

    coverage.Coverage(config_file=os.environ["COV_SUB_RC"], context=os.environ.get("COV_CTX", "sub:?"),
                      data_suffix=True, auto_data=True).start()
