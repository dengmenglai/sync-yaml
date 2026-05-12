"""
YAML 配置渲染工程
支持多环境变量分离、模板渲染、配置差异对比
"""
import os
import re
import yaml
import argparse
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from copy import deepcopy


@dataclass
class RendererConfig:
    """渲染器配置"""
    base_path: Path = Path(".")
    template_dir: str = "templates"
    vars_dir: str = "vars"
    output_dir: str = "output"
    
    @property
    def templates_path(self) -> Path:
        return self.base_path / self.template_dir
    
    @property
    def vars_path(self) -> Path:
        return self.base_path / self.vars_dir
    
    @property
    def output_path(self) -> Path:
        return self.base_path / self.output_dir


class YAMLRenderer:
    """YAML 配置渲染引擎"""
    
    def __init__(self, config: Optional[RendererConfig] = None):
        self.config = config or RendererConfig()
    
    def load_yaml(self, file_path: Path) -> Dict[str, Any]:
        """加载 YAML 文件"""
        if not file_path.exists():
            return {}
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    
    def save_yaml(self, data: Dict, file_path: Path):
        """保存 YAML 文件"""
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(file_path, 'w', encoding='utf-8') as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
    
    def merge_vars(self, *dicts: Dict) -> Dict:
        """深度合并多个字典"""
        result = {}
        for d in dicts:
            if not d:
                continue
            for key, value in d.items():
                if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                    result[key] = self.merge_vars(result[key], value)
                else:
                    result[key] = deepcopy(value)
        return result
    
    def get_nested_value(self, data: Dict, path: str) -> Any:
        """获取嵌套字典的值，支持点号访问"""
        keys = path.strip().split('.')
        value = data
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return None
        return value
    
    def render_string(self, text: str, variables: Dict) -> str:
        """渲染字符串中的 {{ var }} 或 {{ var|default('x') }}"""
        pattern = r'\{\{\s*([^}]+?)\s*\}\}'
        
        def replace(match):
            expr = match.group(1).strip()
            
            # 处理默认值 {{ var|default('value') }}
            if '|default' in expr:
                var_path, default_expr = expr.split('|default', 1)
                var_path = var_path.strip()
                # 提取默认值
                default_match = re.search(r'\(?[\'"]([^\'"]*)[\'"]\)?', default_expr)
                default_value = default_match.group(1) if default_match else ''
                
                value = self.get_nested_value(variables, var_path)
                return str(value) if value is not None else default_value
            
            # 普通变量
            value = self.get_nested_value(variables, expr)
            return str(value) if value is not None else match.group(0)
        
        return re.sub(pattern, replace, text)
    
    def render_value(self, value: Any, variables: Dict) -> Any:
        """递归渲染值"""
        if isinstance(value, str):
            return self.render_string(value, variables)
        elif isinstance(value, dict):
            return {k: self.render_value(v, variables) for k, v in value.items()}
        elif isinstance(value, list):
            return [self.render_value(item, variables) for item in value]
        return value
    
    def load_vars_for_env(self, env: str) -> Dict:
        """加载指定环境的所有变量（base + 环境变量）"""
        base_vars = self.load_yaml(self.config.vars_path / "base.yaml")
        env_vars = self.load_yaml(self.config.vars_path / f"{env}.yaml")
        
        merged = self.merge_vars(base_vars, env_vars)
        merged['env'] = {'name': env}  # 添加环境标识
        return merged
    
    def render_template_file(self, template_name: str, env: str) -> Dict:
        """渲染单个模板文件"""
        variables = self.load_vars_for_env(env)
        template_path = self.config.templates_path / template_name
        template_data = self.load_yaml(template_path)
        return self.render_value(template_data, variables)
    
    def render_env(self, env: str) -> Dict[str, Dict]:
        """渲染指定环境的所有模板"""
        results = {}
        
        if not self.config.templates_path.exists():
            print(f"⚠ 模板目录不存在: {self.config.templates_path}")
            return results
        
        for template_file in self.config.templates_path.glob("*.yaml"):
            if template_file.name.startswith('_'):
                continue
            name = template_file.stem
            results[name] = self.render_template_file(template_file.name, env)
            
            # 保存到 output
            output_file = self.config.output_path / env / f"{name}.yaml"
            self.save_yaml(results[name], output_file)
        
        return results
    
    def diff_envs(self, env1: str, env2: str) -> Dict[str, tuple]:
        """对比两个环境的配置差异"""
        results1 = self.render_env(env1) if not hasattr(self, '_cache') else None
        results2 = self.render_env(env2) if not hasattr(self, '_cache') else None
        
        # 简化版本：直接读取已渲染的文件对比
        diff = {}
        path1 = self.config.output_path / env1
        path2 = self.config.output_path / env2
        
        if path1.exists():
            for f in path1.glob("*.yaml"):
                data1 = self.load_yaml(f)
                data2 = self.load_yaml(path2 / f.name) if (path2 / f.name).exists() else {}
                if data1 != data2:
                    diff[f.stem] = (data1, data2)
        
        return diff


class ConfigManager:
    """配置管理命令行工具"""
    
    def __init__(self, base_path: str = "."):
        self.base_path = Path(base_path)
        self.renderer = YAMLRenderer(RendererConfig(base_path=self.base_path))
        self._init_directories()
    
    def _init_directories(self):
        """初始化目录结构"""
        dirs = ['templates', 'vars', 'output']
        for d in dirs:
            (self.base_path / d).mkdir(parents=True, exist_ok=True)
        
        # 创建示例文件
        self._create_examples()
    
    def _create_examples(self):
        """创建示例文件"""
        # 示例模板
        if not (self.base_path / "templates" / "app.yaml").exists():
            example_template = """# 应用配置模板
app:
  name: {{ app.name }}
  version: {{ app.version }}
  
database:
  host: {{ db.host }}
  port: {{ db.port }}
  name: {{ db.name }}
  user: {{ db.user }}
  # 密码不渲染，保留占位符
  password: ${DB_PASSWORD}
  
redis:
  host: {{ redis.host }}
  port: {{ redis.port }}
  
env: {{ env.name }}
"""
            (self.base_path / "templates" / "app.yaml").write_text(example_template, encoding='utf-8')
        
        # 基础变量
        if not (self.base_path / "vars" / "base.yaml").exists():
            base_vars = """# 基础配置（所有环境共享）
app:
  name: my-application
  version: "1.0.0"

db:
  port: 3306
  user: app_user

redis:
  port: 6379
"""
            (self.base_path / "vars" / "base.yaml").write_text(base_vars, encoding='utf-8')
        
        # 开发环境
        if not (self.base_path / "vars" / "dev.yaml").exists():
            dev_vars = """# 开发环境配置
db:
  host: localhost
  name: app_dev
  user: root

redis:
  host: localhost
"""
            (self.base_path / "vars" / "dev.yaml").write_text(dev_vars, encoding='utf-8')
        
        # 测试环境
        if not (self.base_path / "vars" / "test.yaml").exists():
            test_vars = """# 测试环境配置
db:
  host: test-db.internal
  name: app_test
  user: test_user

redis:
  host: test-redis.internal
"""
            (self.base_path / "vars" / "test.yaml").write_text(test_vars, encoding='utf-8')
        
        # 生产环境
        if not (self.base_path / "vars" / "prod.yaml").exists():
            prod_vars = """# 生产环境配置
db:
  host: prod-db.example.com
  name: app_prod
  user: prod_user

redis:
  host: prod-redis.example.com
"""
            (self.base_path / "vars" / "prod.yaml").write_text(prod_vars, encoding='utf-8')
    
    def render(self, env: str):
        """渲染指定环境"""
        print(f"\n📦 渲染环境: {env}")
        print("-" * 40)
        
        results = self.renderer.render_env(env)
        
        print(f"\n✅ 完成! 输出目录: output/{env}/")
        for name in results.keys():
            print(f"   └── {name}.yaml")
        
        return results
    
    def render_all(self):
        """渲染所有环境"""
        envs = [f.stem for f in self.base_path.glob("vars/*.yaml") if f.stem != 'base']
        
        for env in envs:
            self.render(env)
            print()
    
    def diff(self, env1: str, env2: str):
        """对比两个环境的差异"""
        # 先渲染两个环境
        self.render(env1)
        self.render(env2)
        
        print(f"\n🔍 对比 {env1} vs {env2}")
        print("-" * 40)
        
        diff = self.renderer.diff_envs(env1, env2)
        
        if not diff:
            print("✅ 两个环境配置完全相同")
            return
        
        for name, (data1, data2) in diff.items():
            print(f"\n📄 {name}.yaml 差异:")
            
            def find_diff(d1, d2, path=""):
                diffs = []
                all_keys = set(d1.keys()) | set(d2.keys())
                for key in all_keys:
                    p = f"{path}.{key}" if path else key
                    if key not in d1:
                        diffs.append(f"  + {p}: {d2[key]}")
                    elif key not in d2:
                        diffs.append(f"  - {p}: {d1[key]}")
                    elif d1[key] != d2[key]:
                        if isinstance(d1[key], dict) and isinstance(d2[key], dict):
                            diffs.extend(find_diff(d1[key], d2[key], p))
                        else:
                            diffs.append(f"  - {p}: {d1[key]}")
                            diffs.append(f"  + {p}: {d2[key]}")
                return diffs
            
            for d in find_diff(data1, data2):
                print(d)
    
    def init(self):
        """重新初始化示例文件"""
        shutil.rmtree(self.base_path / "templates")
        shutil.rmtree(self.base_path / "vars")
        shutil.rmtree(self.base_path / "output")
        self._init_directories()
        print("✅ 初始化完成，已创建示例文件")


def main():
    parser = argparse.ArgumentParser(description="YAML 配置渲染工具")
    parser.add_argument('command', choices=['render', 'diff', 'init'], 
                        help='命令: render(渲染), diff(对比), init(初始化示例)')
    parser.add_argument('--env', '-e', help='指定环境 (dev/test/prod)')
    parser.add_argument('--env1', help='对比环境1')
    parser.add_argument('--env2', help='对比环境2')
    parser.add_argument('--path', '-p', default='.', help='工程路径')
    
    args = parser.parse_args()
    manager = ConfigManager(args.path)
    
    if args.command == 'render':
        if args.env:
            manager.render(args.env)
        else:
            manager.render_all()
    
    elif args.command == 'diff':
        if args.env1 and args.env2:
            manager.diff(args.env1, args.env2)
        else:
            print("❌ 请指定两个环境: --env1 dev --env2 test")
    
    elif args.command == 'init':
        manager.init()


if __name__ == '__main__':
    main()
