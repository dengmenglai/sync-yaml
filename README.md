# YAML 配置渲染工程

一个轻量但完整的 YAML 配置多环境渲染工具，支持变量分离、模板渲染、差异对比。

## 快速开始

```bash
cd yaml-renderer
pip install -r requirements.txt

# 初始化示例
python yaml_renderer.py init

# 渲染指定环境
python yaml_renderer.py render --env dev
python yaml_renderer.py render --env prod

# 渲染所有环境
python yaml_renderer.py render

# 对比两个环境差异
python yaml_renderer.py diff --env1 dev --env2 prod
```

## 目录结构

```
yaml-renderer/
├── yaml_renderer.py      # 主程序
├── requirements.txt
│
├── templates/            # YAML 模板（使用变量占位符）
│   └── app.yaml
│
├── vars/                 # 变量文件（真实敏感数据）
│   ├── base.yaml         # 基础变量（所有环境共享）
│   ├── dev.yaml          # 开发环境
│   ├── test.yaml         # 测试环境
│   └── prod.yaml         # 生产环境
│
└── output/               # 渲染结果
    ├── dev/
    ├── test/
    └── prod/
```

## 变量语法

在模板中使用 `{{ variable }}` 引用变量：

```yaml
# templates/app.yaml
database:
  host: {{ db.host }}
  port: {{ db.port | default('3306') }}  # 带默认值
```

层级访问用点号分隔：

```yaml
app:
  name: {{ app.name }}
```

## 使用方式

### 1. 创建模板文件

在 `templates/` 目录下创建 YAML 模板：

```yaml
# templates/service.yaml
service:
  name: {{ service.name }}
  replicas: {{ service.replicas }}
  
database:
  host: {{ db.host }}
  credentials:
    username: {{ db.user }}
    # 不渲染敏感字段，保留原样或用环境变量
    password: ${DB_PASSWORD}
```

### 2. 创建变量文件

#### 基础变量 (vars/base.yaml)
所有环境共享的默认配置：

```yaml
service:
  name: my-app
  replicas: 1

db:
  port: 3306
```

#### 环境变量 (vars/{env}.yaml)
各环境特有的配置，会覆盖 base：

```yaml
# vars/dev.yaml
service:
  replicas: 1
db:
  host: localhost
  user: root
```

```yaml
# vars/prod.yaml
service:
  replicas: 5
db:
  host: prod-db.example.com
  user: prod_user
```

### 3. 渲染配置

```bash
# 渲染开发环境
python yaml_renderer.py render -e dev

# 渲染生产环境
python yaml_renderer.py render -e prod

# 渲染所有环境
python yaml_renderer.py render
```

### 4. 查看差异

```bash
python yaml_renderer.py diff --env1 dev --env2 prod
```

## API 使用

也可以作为模块导入使用：

```python
from yaml_renderer import YAMLRenderer, RendererConfig

# 自定义配置
config = RendererConfig(
    base_path="/path/to/project",
    template_dir="templates",
    vars_dir="vars",
    output_dir="output"
)

renderer = YAMLRenderer(config)

# 渲染单个环境
results = renderer.render_env("prod")

# 渲染单个模板
config = renderer.render_template_file("app.yaml", "dev")
```
