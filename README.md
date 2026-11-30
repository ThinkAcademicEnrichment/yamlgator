# yamlgator

`yamlgator` is a powerful YAML preprocessor and macro engine designed to make your configuration files dynamic and manageable. It transforms simple, templated YAML files into fully resolved, complex configurations by handling variables, conditionals, loops, file imports, Python code execution, and more.

## Installation

Install `yamlgator` directly from PyPI:

```bash
pip install yamlgator
```

## Core Concept and Basic Usage

The workflow is straightforward:

1. Create a YAML file with the required `_yamlgator: "1.0"` header and `))` directives.
2. Load your root YAML file using `YAMLator.load()`.
3. Optionally run `.validate()` for pre-flight syntax, cycle, and semantic checks.
4. Call `.transform()` to resolve all directives into a standard `Tree` object.

Here is a "Hello, World" example:

```python
from yamlgator import YAMLator

# 1. A YAML string with a v1.0 header and a variable placeholder
yaml_string = """
_yamlgator: "1.0"
name: world
message: Hello ))name!
"""

# 2. Load the YAML
yator = YAMLator.load(io.StringIO(yaml_string))

# 3. Validate and transform it
assert yator.validate() == []
resolved_tree = yator.transform()

# 4. Use the result
print(resolved_tree)
```

**Output:**

```yaml
_yamlgator: '1.0'
name: world
message: Hello world!
```

---

## Transformations Reference

`yamlgator`'s power comes from its transformation directives. All directives start with `))`.

### Value Substitution (`transform_values`)

#### Simple Values
Substitutes placeholders with values defined elsewhere in the tree. Use `))key` for simple lookups or `)){path/to/key}` for full keychain lookups.

**Input:**

```yaml
_yamlgator: "1.0"
server:
  host: 127.0.0.1
  port: 8080
app:
  api_url: http://)){server/host}:)){server/port}/api
  greeting: Welcome, ))user!
  # String values can be sliced
  mask: )){server/host}[:3].x.x.x
user: Alice
```

**Output:**

```yaml
_yamlgator: '1.0'
server:
  host: 127.0.0.1
  port: 8080
app:
  api_url: http://127.0.0.1:8080/api
  greeting: Welcome, Alice!
  mask: 127.x.x.x
user: Alice
```

#### Path Values
Because of the unbraced single-key syntax (e.g., `))name`), path separators immediately following an unbraced reference must be doubled (`//`), or the reference must be wrapped in braces (`)){work-dir}/tmpfs`). For braced references, an unwrap `/` always goes *inside* the braces (`)){a/}`); any `/` outside `}` is literal text.

**Input:**

```yaml
_yamlgator: "1.0"
project-name: my-project
work-dir: /mnt/work
tmpfs-dir:
  )){work-dir}/tmpfs
tmpfs-2-dir:
  ))work-dir//tmpfs
tmp-dir:
  )){tmpfs-dir}/))project-name
tmp-2-dir:
  ))tmpfs-dir//))project-name
log-dir:
  )){tmpfs-dir}/logs
log-2-dir:
  ))tmpfs-dir//logs
```

**Output:**

```yaml
_yamlgator: '1.0'
project-name: my-project
work-dir: /mnt/work
tmpfs-dir:
  /mnt/work/tmpfs
tmpfs-2-dir:
  /mnt/work/tmpfs
tmp-dir:
  /mnt/work/tmpfs/my-project
tmp-2-dir:
  /mnt/work/tmpfs/my-project
log-dir:
  /mnt/work/tmpfs/logs
log-2-dir:
  /mnt/work/tmpfs/logs
```

### Key Substitution (`transform_keys`)

Uses a variable to define the name of a key itself, allowing for dynamic structures.

**Input:**

```yaml
_yamlgator: "1.0"
a-key:
  A_VALUE
)){a-key}-key:
  A_VALUE_2
)){A_VALUE-key}-key:
  A_VALUE_3
b-key:
  c-key:
    C_VALUE
)){b-key/c-key}-key:
  C_VALUE_2
key-d:
  key-e:
    ))a-key:
      A Deep Value
key-f:
  key-g:
    ))c-key:
      A Deeper Value
key-h:
  key-i:
    )){b-key/c-key}:
      A Deeper Value by keychain
key-j:
  ))a-key:
    key-x:
      X
    key-y:
      Y
```

**Output:**

```yaml
_yamlgator: '1.0'
a-key:
  A_VALUE
A_VALUE-key:
  A_VALUE_2
A_VALUE_2-key:
  A_VALUE_3
b-key:
  c-key:
    C_VALUE
C_VALUE-key:
  C_VALUE_2
key-d:
  key-e:
    A_VALUE:
      A Deep Value
key-f:
  key-g:
    C_VALUE:
      A Deeper Value
key-h:
  key-i:
    C_VALUE:
      A Deeper Value by keychain
key-j:
  A_VALUE:
    key-x:
      X
    key-y:
      Y
```

### Looping Keys (`transform_for_keys`)

Iterates over a YAML list using `))${var in iterable}/:` to dynamically expand a template block once per item. The trailing `/` strips the loop wrapper key and merges each iteration's keys into the parent mapping.

**Input:**

```yaml
_yamlgator: "1.0"
site-list:
  - alpha
  - beta
sites:
  alpha:
    port: 8001
  beta:
    port: 8002
primary-domains:
  alpha:
    alpha.example
  beta:
    beta.example
reverse-proxy:
  ))${site in site-list}:
    ))site:
      upstream: http://127.0.0.1:)){sites/)){site}/port}
))${site-name in site-list}/:
  caddy-conf: |
    www.))primary-domains/))site-name {
      import access_log
      redir https://))primary-domains/))site-name{uri} permanent
    }
```

**Output:**

```yaml
_yamlgator: '1.0'
site-list:
  - alpha
  - beta
sites:
  alpha:
    port: 8001
  beta:
    port: 8002
primary-domains:
  alpha:
    alpha.example
  beta:
    beta.example
reverse-proxy:
  alpha:
    upstream: http://127.0.0.1:8001
  beta:
    upstream: http://127.0.0.1:8002
caddy-conf: |
  www.alpha.example {
    import access_log
    redir https://alpha.example{uri} permanent
  }
  www.beta.example {
    import access_log
    redir https://beta.example{uri} permanent
  }
```

### Positional Variables (`transform_ats`)

Accesses key names relative to the current node's position. `))@` refers to the current key name, `)){@}` to its full keychain, and `))@[-1]` to the parent key name.

**Input:**

```yaml
_yamlgator: "1.0"
config:
  a-key:
    ))@
  b-key:
    B_VALUE
  c-key:
    ))b-key
  d-key:
    The full name of this key is )){@}
  e-key:
    f-key:
      The short name of this key is ))@
    g-key: |
      This key is called both ))@ and )){@} depending
      on how the at variable is used.
  h-key:
    l-key: |
      this key's parent is ))@[-1] and it must work
      in multiline mode.
    m-key:
      this key's parent's parent is ))@[-2]
  g-key:
    i-key:
      the full name of this key's parent is )){@[-1]}
    j-key:
      k-key: |
        the full name of this key's parent's parent is )){@[-2]}
        and it must work in multiline mode.
    n-key:
      - this key is the ))@ key
      - this key's parent is the ))@[-1] key
      - this key's parent's parent is the ))@[-2] key
      - this key has a dash after it ))@[-1]-
  linux:
    version: 6.4.12
    vVx: v6.x
    ext: xz
    fetch-urls:
      - https://cdn.kernel.org/pub/))@[-1]/kernel/)){))@[-1]/vVx}/))@[-1]-)){))@[-1]/version}.tar.)){))@[-1]/ext}
  # Staged directive idiom: emits ))project-type/ for downstream resolution
  project-type:
    ))))@/
```

**Output:**

```yaml
_yamlgator: '1.0'
config:
  a-key:
    a-key
  b-key:
    B_VALUE
  c-key:
    B_VALUE
  d-key:
    The full name of this key is config/d-key
  e-key:
    f-key:
      The short name of this key is f-key
    g-key: |
      This key is called both g-key and config/e-key/g-key depending
      on how the at variable is used.
  h-key:
    l-key: |
      this key's parent is h-key and it must work
      in multiline mode.
    m-key:
      this key's parent's parent is config
  g-key:
    i-key:
      the full name of this key's parent is config/g-key
    j-key:
      k-key: |
        the full name of this key's parent's parent is config/g-key
        and it must work in multiline mode.
    n-key:
      - this key is the n-key key
      - this key's parent is the g-key key
      - this key's parent's parent is the config key
      - this key has a dash after it g-key-
  linux:
    version: 6.4.12
    vVx: v6.x
    ext: xz
    fetch-urls:
      - https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.4.12.tar.xz
  project-type:
    ))project-type/
```

### Conditional Values (`transform_ifs`)

Sets a value based on a condition using `))?{condition :value_if_true :value_if_false}`. Supports `|`, `&`, `==`, `!=`, `!`, parentheses, and quoted strings (including colons inside quotes).

**Input:**

```yaml
_yamlgator: "1.0"
settings:
  debug_mode: true
  log_level: ))?{debug_mode :DEBUG :INFO}
# Use ))@[-1] to target settings-2/debug_mode instead of settings/debug_mode
settings-2:
  debug_mode: n
  log_level: ))?{ ! ))@[-1]/debug_mode :INFO :DEBUG}
is-prod: y
endpoint: ))?{ is-prod :'https://mcshell.org:443' :'http://127.0.0.1:8000' }

a:
  f: A
  g: hello
b: B
c: |
  some multiline
  text
d: False
e: ))?{ b == a/f & 'hello' == a/g :c :'I am False' }
# Omitting the false branch returns an empty string
f: ))?{ b != a/f & 'hello' == a/g :'I am True' }
g: ))?{ b == a/f & 'hello' == a/g :'I am True' }
h: ))?{ b != a/f & 'hello' == a/g :'I am True' :'I am False' }
i: ))?{ b == a/f | 'hello' == a/g :c :d }
```

**Output:**

```yaml
_yamlgator: '1.0'
settings:
  debug_mode: true
  log_level: DEBUG
settings-2:
  debug_mode: n
  log_level: INFO
is-prod: y
endpoint: https://mcshell.org:443
a:
  f: A
  g: hello
b: B
c: |
  some multiline
  text
d: False
e: I am False
f: I am True
g: ''
h: I am True
i: |
  some multiline
  text
```

### Conditional Keys (`transform_if_keys`)

Includes or excludes an entire block of YAML based on a condition.

**Input:**

```yaml
_yamlgator: "1.0"
is-a: y
some-data: hello
more-data: goodbye
# A trailing slash trims the root key of the case
))?{is-a}/:
  yes:
    my-yes-data: yes
  no:
    my-no-data: no
# No trailing slash preserves the root key of the case
))?{!is-a}:
  yes:
    my-yes-data: yes
  no:
    my-no-data: no
even-more-data: hohum
a-string:
  hello
# Slicing is permitted in comparisons
))?{a-string[:-1] == 'hell'}/:
  yes:
    correct:
      1
  no:
    incorrect:
      0
enable_monitoring: false
# This entire block will be removed from the output
))?{enable_monitoring}:
  monitoring:
    endpoint: http://monitor.svc.cluster.local
    port: 9090
```

**Output:**

```yaml
_yamlgator: '1.0'
is-a: y
some-data: hello
more-data: goodbye
my-yes-data: yes
no:
  my-no-data: no
even-more-data: hohum
a-string:
  hello
correct:
  1
enable_monitoring: false
```

### File Merging (`transform_imports`)

Merges the contents of an external YAML file into the current tree using `))+key`.

**`data/tree-data.yaml`:**

```yaml
u:
  v: V
  w: W
x:
  y: Y
  z: Z

uu:
  vv: ./more-tree-data.yaml#uu/vv/
  ww: ./more-tree-data.yaml#uu/ww/
```

**`data/more-tree-data.yaml`:**

```yaml
uu:
  vv: VV
  ww: WW
```

**Input:**

```yaml
_yamlgator: "1.0"
config:
  # Paths are relative to the current file and must use './' or '/'
  ))+some-data:
    ./data/tree-data.yaml#uu
  ))+some-more-data:
    ./data/more-tree-data.yaml#uu/
```

**Output:**

```yaml
_yamlgator: '1.0'
config:
  uu:
    vv: VV
    ww: WW
  vv: VV
  ww: WW
```

### YAML Embedding (`transform_yaml`)

Embeds an external YAML file or fragment as a structured value under a key, using `./data/tree-data.yaml` and `./data/more-tree-data.yaml` defined above.

**Input:**

```yaml
_yamlgator: "1.0"
my-choice: uu
a:
  - ./data/tree-data.yaml#u
  - ./data/tree-data.yaml#))my-choice
```

**Output:**

```yaml
_yamlgator: '1.0'
my-choice: uu
a:
  u:
    v: V
    w: W
  uu:
    vv: VV
    ww: WW
```

### Plain Text Embedding (`transform_plaintext`)

Embeds the raw content of any file as a multiline string by appending `#` to the filename.

**`./data/plaintext.txt`:**

```bash
Here is some plain text.

# its structure should be preserved as a multi-line value under a key in a YAML file
))a-key = 1000


/dev/nvme0n1p1          /boot           vfat            noauto,noatime  1 2
```

**Input:**

```yaml
_yamlgator: "1.0"
config:
  a-key: A_VALUE
  some-plaintext-data:
    ./data/plaintext.txt#
```

**Output:**

```yaml
_yamlgator: '1.0'
config:
  a-key: A_VALUE
  some-plaintext-data: |
    Here is some plain text.

    # its structure should be preserved as a multi-line value under a key in a YAML file
    A_VALUE = 1000


    /dev/nvme0n1p1          /boot           vfat            noauto,noatime  1 2
```

### Python Execution (`transform_bangs`)

Subclass `YAMLator` to expose custom Python functions callable inline via `))!func(args)`.

```python
from yamlgator import YAMLator

class BangYAMLator(YAMLator):
    def short_uuid(self):
        import uuid
        return str(uuid.uuid1())[:4]

    def uuid(self):
        import uuid
        return str(uuid.uuid1())

    def token_hex(self, n):
        import secrets
        return str(secrets.token_hex(n))

    def date(self, date_fmt_str):
        import datetime
        return datetime.datetime.now().strftime(date_fmt_str)

    def replace(self, s, char1, char2):
        return str(s).replace(char1, char2)

yaml_string = """
_yamlgator: "1.0"
short-id: ))!short_uuid()
long-id: ))!uuid()
token: ))!token_hex(16)
now: ))!date('%Y-%m-%dT%H:%M:%S.%f')
a-key: xxx-xxx
substring-to-replace: 'x-x'
replacement-substring: y_y
replace-))substring-to-replace/-with-)){replacement-substring}-in-))a-key: ))!replace('))a-key','))substring-to-replace','))replacement-substring')
"""

bangyator = BangYAMLator.load(io.StringIO(yaml_string))
resolved_tree = bangyator.transform()
print(resolved_tree)
```

**Output (example):**

```yaml
_yamlgator: '1.0'
short-id: 08de
long-id: 08de36da-8da6-11f0-bf3d-107b444d8de9
token: 286488924293f9a8339917f4195c02b1
now: '2025-09-09T13:54:30.137823'
a-key: xxx-xxx
substring-to-replace: x-x
replacement-substring: y_y
replace-x-x-with-y_y-in-xxx-xxx: xxy_yxx
```

## Validation

Before running a transformation, call `.validate()` to perform pre-flight version, syntax, circular-dependency, undefined-variable, ambiguity, and embedded-file checks.

```python
from yamlgator import YAMLator

yaml_string = """
_yamlgator: "1.0"
service-a:
  endpoint: https://api.example.com/)){service-b/path}

service-b:
  path: v2/data/)){service-c/assets}

service-c:
  assets: static/)){service-a/endpoint}

service-d:
  widgets: ))service-d

service-e:
  garbage: )){config/unknown-stuff}

service-f:
  value: SERVICE_F
service-g:
  bad-token: ))service-ff//THINGS
"""
yator = YAMLator.load(io.StringIO(yaml_string))

for issue in yator.validate():
    print(f"\t{issue}")
```

**Output:**

```terminaloutput
    Circular dependency found: service-a/endpoint -> service-b/path -> service-c/assets
    Warning: Undefined variable ')){config/unknown-stuff}' is found.
    Warning: Undefined variable '))service-ff' is found.
```

## Hidden Keys

Prefixing any key name with an underscore (`_`) hides it from the transformation engine while allowing its value to be accessed via `))` syntax.

**Input:**

```yaml
_yamlgator: "1.0"
a: A
_project-name-template: ))@-project
super-project-name: )){_project-name-template}
```

**Output:**

```yaml
_yamlgator: '1.0'
a: A
_project-name-template: ))@-project
super-project-name: super-project-name-project
```

## Advanced Usage: Automatic Type Conversion

`yamlgator` can automatically convert string values from your YAML file into rich Python objects like `pathlib.Path`, `yarl.URL`, or `bool` when you use `set_config_attrs()`.

| Key Pattern | Description | Converted Type |
| :--- | :--- | :--- |
| `is-` or `use-` (prefix) | For boolean flags (e.g., `is-enabled`). | `bool` |
| `-path` or `-dir` (suffix) | For file system paths (e.g., `output-dir`). | `pathlib.Path` |
| `-url` (suffix) | For URLs (e.g., `api-url`). | `yarl.URL` |

```python
import pathlib
from yarl import URL
from yamlgator import YAMLator

class MyConfig(YAMLator):
    WORK_DIR = None
    IS_PRODUCTION = None
    API_URL = None

yaml_string = """
_yamlgator: "1.0"
config:
  work-dir: /tmp/data
  is-production: y
  api-url: https://api.example.com
"""

config = MyConfig.load(io.StringIO(yaml_string))
config.transform()
config.set_config_attrs()

assert isinstance(config.WORK_DIR, pathlib.Path)
assert isinstance(config.IS_PRODUCTION, bool) and config.IS_PRODUCTION is True
assert isinstance(config.API_URL, URL)
```