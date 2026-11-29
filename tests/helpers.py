from latticefire import Machine
from veyrforge import assemble


def run(src, **kw):
    m = Machine(**kw).load(assemble(src))
    return m.run()


def const(v):
    return f"{v:#x}"


def read(path):
    with open(path) as f:
        return f.read()
