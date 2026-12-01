# translations

外文书籍翻译项目，按系列或作者，再按主题或书名，保存原书、Markdown译稿、配套资料与维护工具。

## 书籍目录

| 系列／作者 | 主题／书籍 | 内容 |
|---|---|---|
| [剑桥历史系列](<cambridge_history/README.md>) | [基督教史](<cambridge_history/christianity/README.md>) | 九卷中文校订版PDF、原书和中文分章维护稿 |
| [剑桥历史系列](<cambridge_history/README.md>) | [中国史](<cambridge_history/china/README.md>) | 英文原书、卷册清单及补充来源；从第15卷开始倒序翻译，第15卷873页中文校订版已交付（缺索引，第1章另附补译） |
| [讲谈社](<kodansha/README.md>) | [日本的历史](<kodansha/history_of_japan/README.md>) | 全套26卷书目（含已出版中文版豆瓣链接）；已收8卷（7卷日文原书、9份本地中文译本）。[第1卷《绳文生活志》中文校订版297页](<kodansha/history_of_japan/第一卷/output/pdf/第一卷 绳文生活志 中文校订版.pdf>)；[第10卷《蒙古袭来与德政令》中文校订版302页](<kodansha/history_of_japan/第十卷/output/pdf/第十卷 蒙古袭来与德政令 中文校订版.pdf>)；[第21卷《明治人的才干》中文校订版330页](<kodansha/history_of_japan/第二十一卷/output/pdf/第二十一卷 明治人的才干 中文校订版.pdf>)；[第22卷《政党政治与天皇》中文校订版309页](<kodansha/history_of_japan/第二十二卷/output/pdf/第二十二卷 政党政治与天皇 中文校订版.pdf>)；[第23卷《帝国的昭和》中文校订版326页](<kodansha/history_of_japan/第二十三卷/output/pdf/第二十三卷 帝国的昭和 中文校订版.pdf>)；[第24卷《战后与高速增长的终结》中文校订版311页](<kodansha/history_of_japan/第二十四卷/output/pdf/第二十四卷 战后与高速增长的终结 中文校订版.pdf>)；[第25卷《日本何去何从》中文校订版259页](<kodansha/history_of_japan/第二十五卷/output/pdf/第二十五卷 日本何去何从 中文校订版.pdf>) |
| [马克斯·韦伯](<max_weber/README.md>) | [新教伦理与资本主义精神](<max_weber/protestant_ethic/README.md>) | 德文原书、中文终校稿、110页中文校订版PDF、历次底稿及工具 |
| [托马斯·索维尔](<thomas_sowell/README.md>) | [知识与决策](<thomas_sowell/knowledge_and_decisions/README.md>) | 原书、完整中文校订稿及388页中文校订版PDF |

~~~text
translations/
├── AGENTS.md
├── docs/
│   ├── codex_translation_optimization_guide.md
│   └── codex_optimization_prompts.md
├── cambridge_history/
│   ├── china/
│   │   ├── 英文原书PDF及施拉姆补充来源
│   │   ├── 第十五卷/
│   │   ├── data/
│   │   ├── reports/
│   │   └── output/pdf/
│   └── christianity/
│       ├── 01 起源至君士坦丁.pdf … 09 世界基督教（1914-2000）.pdf
│       ├── 第一卷/ … 第九卷/
│       ├── data/
│       ├── scripts/
│       ├── reports/
│       └── output/pdf/
├── kodansha/
│   └── history_of_japan/
│       ├── 日文原书/
│       ├── 中文译本/
│       ├── 第一卷/
│       ├── 第十卷/
│       └── 第二十一卷/ … 第二十五卷/
├── max_weber/
│   └── protestant_ethic/
│       ├── 新教伦理与资本主义精神.pdf
│       ├── 新教伦理与资本主义精神_德文原文.md
│       ├── 新教伦理与资本主义精神_中文终校稿.md
│       ├── data/
│       ├── scripts/
│       ├── reports/
│       └── output/pdf/
└── thomas_sowell/
    └── knowledge_and_decisions/
        ├── 知识与决策.pdf
        ├── 知识与决策（英文全文）.md
        ├── 知识与决策（中文校订版）.md
        ├── chapters/
        ├── data/
        ├── scripts/
        ├── reports/
        └── output/pdf/
~~~

翻译与校订遵循[工作流规范](<AGENTS.md>)。各套书的工具从对应书系或书籍目录运行，具体操作及维护源见各自README。

原书、译稿、图像、必要构建数据及正式中文PDF进入Git，阶段成果和历史版本通过Git提交保存。各书output/pdf中的正式PDF随仓库发布。翻译过程文件全部保存在对应书籍目录内，临时分块、渲染图和排版中间文件放在tmp，不进入Git。默认不再复制原书、逐轮打包或另存正式PDF备份，也不另建项目外的工作目录。
