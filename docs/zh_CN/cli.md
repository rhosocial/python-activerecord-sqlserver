# 命令行：查看方言支持情况

SQL Server 后端自带一个 CLI，用于在不写代码的情况下查看"这个方言答什么、与共有词汇差在哪"，
以及在连上服务器之后读取真实的库结构与配置。

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver --help
```

子命令：`info`、`query`、`introspect`、`status`、`partition`、`named-expression`、`named-procedure`、
`named-procedure-graph`、`named-migration`、`named-connection`。

`partition` 组负责分区维护，包括 CREATE 时的分区子句与 DROP TABLE 计划；其动词与退出码见
[CLI 用法](cli/README.md#partition)。

## `info`：不需要数据库

`info` 只构造方言类，不连接任何服务器：

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver info
python -m rhosocial.activerecord.backend.impl.sqlserver info -v
python -m rhosocial.activerecord.backend.impl.sqlserver info -vv
python -m rhosocial.activerecord.backend.impl.sqlserver info -o json
```

不给 `--database` 或 `--named-connection` 时，它按版本 **16.0.0**（SQL Server 2022）
回答方言类的问题；`--version` 可以模拟其它版本。这是判断"框架认为这个引擎能做什么"
的入口。它回答的是**能力面**，不是"服务器此刻有什么"。

### 读输出

末尾会多出一节：

```text
Capability Groups (support degree):
  93 groups (47 generic, 46 specific); 947 members:
  479 reuse, 243 override, 225 proprietary; 468 answers differ from the shared vocabulary

  Shared vocabulary (generic layer)
    array                                 3 members  (3 reuse)  yes=0 no=3
    cte                                   2 members  (2 reuse)  yes=0 no=0
    ...
  This backend's own vocabulary (specific layer)
    types                                62 members  (62 proprietary)  yes=31 no=0
    partition                            36 members  (8 override, 28 proprietary)  yes=11 no=9
    dialect                              19 members  (16 override, 3 proprietary)  yes=1 no=0
    ...
```

四个数字是**来由**，不是开关值：

| 词 | 含义 |
|---|---|
| `reuse` | 通用层的实现在生效 |
| `override` | 本后端替换了通用层的 |
| `proprietary` | 通用层从未声明的词汇，本引擎自有 |
| `absent` | 无人声明 |

开关另有一行统计：`yes=… no=…`。若出现 `unresolved=…`，表示那个探针抛了异常——
通常是服务器版本或编译期扩展不足，**不是**"拒绝"。本后端离线运行时，16.0.0 与 12.0.0
下所有开关都有明确答案，因此没有任何组带 `unresolved` 计数；这个字段仍然存在，是因为
探针可以去查询服务器，而它抛异常的原因正是 `-vv` 视图要打印的内容。

`-v` 会在末尾展开"差异清单"：哪些 `generic:` 组被本后端改写了哪些成员，以及哪些
`<backend>:` 组整体属于自有词汇：

```text
  Differences from the shared vocabulary:
  sqlserver:alter_table_modifier (10)
      format_add_column_action
      format_add_masked_action
      ...
```

### `-vv`：诊断视图

`-vv` 会为每个成员追加一行，给出**答案、来由、以及生效声明的类**：

```text
    explain                              14 members  (14 override)  yes=3 no=10
        format_explain_statement                 -            override   <- SQLServerExplainMixin
        supports_explain_analyze                 True         override   <- SQLServerExplainMixin
    dialect                              19 members  (16 override, 3 proprietary)  yes=1 no=0
        format_inline_index                      -            proprietary <- SQLServerDialect
        supports_database_assigned_integer_column True         proprietary <- SQLServerDialect
```

`<-` 右边那一列最值得看：

- 提供者是某个**域 mixin** → 正常，答案属于它所在的域。`explain` 就是由
  `SQLServerExplainMixin` 作答。
- 提供者是**方言类自身** → 答案写在了组合骨架上，而那里不是能力域。
- 开关显示 `unresolved(…)` → 依赖服务器状态，不可当作拒绝。

`dialect` 就是第二种形态，而且它的成员数是有意压小的：**19 个成员**——18 个语句格式化器
加 1 个开关（`supports_database_assigned_integer_column`），因为类型相关的答案已经移到了
`types`（**62 个成员**），分区相关的答案移到了 `partition`（**36 个成员**），各自拥有独立
的域 mixin。留在类上的只是语句适配器，不是能力域；19 个成员的 `dialect` 组是设计结果，
不是能力面缺失。

### `-o json`

JSON 里同一个结构位于 `capability_surface` 键下，含 `totals`、`groups`、`differences`，
另有 `target` 与 `dialect_class` 标明描述的是谁。成员的逐项细节**默认不携带**——它按成员
重复一个全限定类名，会占掉绝大部分体积；只有 `-vv` 时才带上。

## `rich` 是可选依赖

装了就渲染成表格与彩色排版；没装则同一命令输出 JSON。两者都是正常结果，不是降级错误：

```bash
pip install rich          # 想要表格
```

程序化调用时不要依赖输出格式，用 `-o json` 明确请求。

给跑本仓库测试的人一句提示：CLI 测试按是否安装 `rich` 拆成了两半。没有 `rich` 的环境里，
离线 CLI 测试会真正执行（实测 378 passed、11 skipped）；装了 `rich` 时，那些"无 rich"
断言改为跳过（3 passed、386 skipped）。该套件更早的版本会在装有 `rich` 时直接把这些断言
判红——那是测试套件的事实，不是 CLI 的行为。

## 连上服务器之后：`status` 与 `introspect`

`info` 说的是**方言类**的答案；要判断**这台服务器**的真实情况，需要先连接。`info` 本身
也接受连接参数：给它 `--database` 或 `--named-connection`，它会先连接并适配再输出，
此时展示的是服务器的答案，而不是类的默认值。

### `status`：服务器此刻的配置与状态

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver status config \
  --host 127.0.0.1 --port 1433 --user sa --password secret --database app
```

可选类型为 `all`（默认）、`config`、`performance`、`connections`、`storage`、`databases`、
`users`；`-o` 接受 `table`、`json`、`csv`、`tsv`。没有 `--database`（或命名连接）时，
命令会在连接之前直接拒绝：

```text
Error: --database is required for status
```

它返回的是活值（版本、配置项、状态计数），与 `info` 的静态答案互补。

### `introspect`：库结构

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver introspect schemas --database app -o json
python -m rhosocial.activerecord.backend.impl.sqlserver introspect tables --database app -o json
python -m rhosocial.activerecord.backend.impl.sqlserver introspect columns orders --database app -o json
python -m rhosocial.activerecord.backend.impl.sqlserver introspect partitions orders --database app -o json
python -m rhosocial.activerecord.backend.impl.sqlserver introspect runtime --database app -o json
```

这一步读的是 catalogue：真实存在哪些 schema、表、列、索引、约束、视图、存储过程、函数、
序列、用户定义类型与分区，还包括 SQL Server 的运维读数（`unused-indexes`、`index-stats`、
`runtime`、`dependencies`）与数据概况（`column-profiles`、`value-samples`、`join-coverage`）。
`columns`、`indexes`、`partitions` 这类表级类型必须给名字，`constraints`、`types`、
`views`、`triggers`、`dependencies` 可选给名字，其余类型不接受名字。它与能力面
是两个不同的问题——能力面说"我能渲染什么语句"，内省说"库里实际有什么"。服务器回答不了的
家族由其探针拒绝（退出码 **2**，`not supported by this server`），语句根本不会发出；
`table-stats` 与 `ddl` 在任何版本上都是这个结果。不给 `--database` 时，命令以退出码 **1**
报 `Error: --database is required for introspection`。

### 版本与版本类型会改变答案

后端连上服务器后会执行 `introspect_and_adapt()`，把服务器的真实版本**以及**
`SERVERPROPERTY('Edition')` 标签写回方言。此后 `supports_*()` 的回答才反映**这台服务器**，
而不是类上的默认值。所以同一个后端：

- 在 `info` 里答的是"类在给定版本上能做什么"（默认 16.0.0）；
- 在连接并适配之后，同一个问题的答案可能不同。

在方言类上直接测得的版本底线：

| `supports_*` | 12.0.0 (2014) | 13.0.0 (2016) | 14.0.0 (2017) |
|--------------|---------------|---------------|---------------|
| `supports_json_type()` | `False` | `True` | `True` |
| `supports_system_versioning()` | `False` | `True` | `True` |
| `supports_sql_graph()` | `False` | `False` | `True` |
| `supports_sequence()` | `True` | `True` | `True` |

版本类型（Edition）同样重要，因为若干开关属于 Enterprise 特性：
`supports_table_partitioning()`（2008+）与 `supports_concurrent_index()`（`ONLINE = ON`）
在版本类型未知时答 `True`，在 Standard / Express / Web / Personal / Azure SQL Database 上答
`False`，在 Enterprise / Developer / Evaluation 上答 `True`。对 16.0.0 方言实测：无
edition 时 `True` / `True`，`Standard Edition (64-bit)` 时 `False` / `False`，
`Developer Edition (64-bit)` 时 `True` / `True`。

要判断一个受版本或版本类型限制的特性到底能不能用，正确顺序是：连接、适配、再问。

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver status config --database app --user sa --password ...
python -m rhosocial.activerecord.backend.impl.sqlserver info --database app -vv
```

`info --database app` 会先适配再输出，所以它的 `-vv` 视图是服务器的答案。若某探针在未连接时
显示 `unresolved(…)`，连上之后再问通常会得到明确的是/否。

## 与代码里调用同一份实现

CLI 与程序用的是同一套内核：

```python
from rhosocial.activerecord.backend.dialect import describe_dialect
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect

surface = describe_dialect(SQLServerDialect())                               # 摘要
detailed = describe_dialect(SQLServerDialect(), include_member_detail=True)  # 诊断视图
```

`describe_dialect` 只需要方言类，不需要连接——这与 `info` 离线可用的原因是同一个。

## 相关文档

- **[能力门控](../en_US/capabilities/README.md)** —— 版本底线与 Enterprise 版本类型限制
- **[数据库内省](../en_US/introspection/README.md)** —— 家族、CLI 类型与退出码
- **[CLI 用法](../en_US/cli/README.md)** —— 连接参数与其余子命令
- **[通用层与具体层](https://github.com/Rhosocial/python-activerecord/blob/main/docs/zh_CN/backend/capability-surface.md)** —— 能力组、来由状态与组合策略
