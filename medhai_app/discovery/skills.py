"""Local (no-AI) skill matching between a job description and your resume."""

from __future__ import annotations

import re
from functools import lru_cache

# canonical name -> aliases (matched case-insensitively as whole tokens)
SKILLS: dict[str, tuple[str, ...]] = {
    # Languages
    "Python": ("python",), "Java": ("java",), "Scala": ("scala",), "Go": ("golang", "go lang"),
    "JavaScript": ("javascript", "ecmascript"), "TypeScript": ("typescript",), "C#": ("c#", "csharp"),
    "C++": ("c++", "cpp"), "C": (), "Rust": ("rust",), "Ruby": ("ruby",), "PHP": ("php",), "Kotlin": ("kotlin",),
    "Swift": ("swift",), "R": (), "SQL": ("sql",), "T-SQL": ("t-sql", "tsql"), "PL/SQL": ("pl/sql", "plsql"),
    "Bash": ("bash", "shell scripting", "shell script"), "PowerShell": ("powershell",), "Perl": ("perl",),
    "MATLAB": ("matlab",), "SAS": ("sas",), "COBOL": ("cobol",), "Dart": ("dart",),
    # Data engineering / big data
    "Spark": ("spark", "apache spark", "pyspark", "spark sql"), "Hadoop": ("hadoop", "hdfs", "mapreduce"),
    "Hive": ("hive",), "Kafka": ("kafka", "apache kafka"), "Flink": ("flink", "apache flink"),
    "Airflow": ("airflow", "apache airflow"), "dbt": ("dbt",), "Databricks": ("databricks",),
    "Snowflake": ("snowflake",), "BigQuery": ("bigquery", "big query"), "Redshift": ("redshift",),
    "Delta Lake": ("delta lake",), "Iceberg": ("iceberg", "apache iceberg"), "Presto/Trino": ("presto", "trino"),
    "ETL/ELT": ("etl", "elt"), "Data Modeling": ("data modeling", "data modelling", "dimensional modeling"),
    "Data Warehouse": ("data warehouse", "data warehousing"), "Data Lake": ("data lake", "lakehouse"),
    "Informatica": ("informatica",), "Talend": ("talend",), "SSIS": ("ssis",), "Fivetran": ("fivetran",),
    "NiFi": ("nifi",), "Beam": ("apache beam",), "Kinesis": ("kinesis",), "Glue": ("aws glue",),
    "EMR": ("emr",), "Synapse": ("synapse",), "Data Factory": ("data factory", "adf"),
    "Pandas": ("pandas",), "NumPy": ("numpy",), "Polars": ("polars",),
    # Databases
    "PostgreSQL": ("postgresql", "postgres"), "MySQL": ("mysql",), "SQL Server": ("sql server", "mssql"),
    "Oracle": ("oracle",), "MongoDB": ("mongodb", "mongo"), "Cassandra": ("cassandra",), "Redis": ("redis",),
    "DynamoDB": ("dynamodb",), "Elasticsearch": ("elasticsearch", "elastic search", "opensearch"),
    "Neo4j": ("neo4j",), "Cosmos DB": ("cosmos db", "cosmosdb"), "Teradata": ("teradata",),
    "ClickHouse": ("clickhouse",), "SQLite": ("sqlite",),
    # Cloud / DevOps
    "AWS": ("aws", "amazon web services"), "Azure": ("azure",), "GCP": ("gcp", "google cloud"),
    "Docker": ("docker",), "Kubernetes": ("kubernetes", "k8s", "eks", "aks", "gke"), "Terraform": ("terraform",),
    "Ansible": ("ansible",), "Jenkins": ("jenkins",), "GitHub Actions": ("github actions",),
    "GitLab CI": ("gitlab ci", "gitlab-ci"), "CI/CD": ("ci/cd", "cicd", "continuous integration"),
    "Linux": ("linux", "unix"), "Lambda": ("lambda", "aws lambda"), "S3": ("s3",), "EC2": ("ec2",),
    "CloudFormation": ("cloudformation",), "Helm": ("helm",), "Prometheus": ("prometheus",),
    "Grafana": ("grafana",), "Datadog": ("datadog",), "Splunk": ("splunk",), "Git": ("git",),
    "Serverless": ("serverless",), "Microservices": ("microservices", "micro services"),
    # Web / backend
    "React": ("react", "reactjs", "react.js"), "Angular": ("angular",), "Vue": ("vue", "vuejs", "vue.js"),
    "Next.js": ("next.js", "nextjs"), "Node.js": ("node.js", "nodejs"), "Express": ("express.js", "expressjs"),
    "Django": ("django",), "Flask": ("flask",), "FastAPI": ("fastapi",), "Spring": ("spring boot", "spring framework", "spring mvc"),
    ".NET": (".net", "dotnet", "asp.net"), "GraphQL": ("graphql",), "REST APIs": ("restful", "rest api", "rest apis", "rest services"),
    "gRPC": ("grpc",), "HTML/CSS": ("html", "css"), "Redux": ("redux",), "Tailwind": ("tailwind",),
    "RabbitMQ": ("rabbitmq",), "Celery": ("celery",),
    # ML / AI
    "Machine Learning": ("machine learning", "ml"), "Deep Learning": ("deep learning",),
    "TensorFlow": ("tensorflow",), "PyTorch": ("pytorch",), "scikit-learn": ("scikit-learn", "sklearn"),
    "NLP": ("nlp", "natural language processing"), "Computer Vision": ("computer vision",),
    "LLMs": ("llm", "llms", "large language models", "generative ai", "genai"), "RAG": ("rag",),
    "LangChain": ("langchain",), "MLflow": ("mlflow",), "Kubeflow": ("kubeflow",), "SageMaker": ("sagemaker",),
    "Vertex AI": ("vertex ai",), "Hugging Face": ("hugging face", "huggingface"), "XGBoost": ("xgboost",),
    "Feature Store": ("feature store",), "MLOps": ("mlops",), "Statistics": ("statistics", "statistical"),
    # Analytics / BI
    "Tableau": ("tableau",), "Power BI": ("power bi", "powerbi"), "Looker": ("looker",), "Excel": ("microsoft excel", "ms excel", "advanced excel", "excel vba"),
    "Qlik": ("qlik", "qlikview", "qliksense"), "SSRS": ("ssrs",), "A/B Testing": ("a/b testing", "ab testing"),
    # Practices / other
    "Agile": ("agile", "scrum"), "Jira": ("jira",), "Data Governance": ("data governance",),
    "Data Quality": ("data quality",), "OAuth": ("oauth",),
    "Salesforce": ("salesforce",), "SAP": ("sap",), "ServiceNow": ("servicenow",),
    "Selenium": ("selenium",), "Cypress": ("cypress",), "Playwright": ("playwright",),
    "Unit Testing": ("unit testing", "pytest", "junit"), "System Design": ("system design", "distributed systems"),
}

# Names that are also everyday words: match only through their aliases.
_ALIASES_ONLY = {"Go", "Spring", "Express", "Glue", "Excel", "REST APIs"}

# Bare one-letter names cause false positives; only match them in clear list contexts.
_SINGLE_LETTER = {"C": r"(?<![A-Za-z0-9+#])C(?=\s*(?:,|/|\+\+|$|\s+and\b|\s+or\b))", "R": r"(?<![A-Za-z0-9])R(?=\s*(?:,|/|$))"}


@lru_cache(maxsize=1)
def _compiled() -> list[tuple[str, re.Pattern]]:
    out = []
    for canon, aliases in SKILLS.items():
        if canon in _SINGLE_LETTER:
            out.append((canon, re.compile(_SINGLE_LETTER[canon], re.MULTILINE)))
            continue
        alts = set(aliases) if canon in _ALIASES_ONLY else set(aliases) | {canon.lower()}
        alts = sorted(alts, key=len, reverse=True)
        body = "|".join(re.escape(a) for a in alts)
        out.append((canon, re.compile(rf"(?<![A-Za-z0-9])(?:{body})(?![A-Za-z0-9+#])", re.IGNORECASE)))
    return out


@lru_cache(maxsize=1)
def _skill_terms() -> frozenset[str]:
    terms = set()
    for canon, aliases in SKILLS.items():
        if canon in _SINGLE_LETTER:
            continue
        terms.update(a.lower() for a in aliases)
        if canon not in _ALIASES_ONLY:
            terms.add(canon.lower())
    terms.update({"j2ee", "jee", "spring", "golang", "node", "ruby on rails", "rails", "salesforce", "mainframe",
                  "sap", "abap", "guidewire", "pega", "mulesoft", "workday", "servicenow", "tibco", "sharepoint"})
    return frozenset(terms)


def is_skill_term(term: str) -> bool:
    """True for a technology keyword ("java", "spring boot", "react") rather than a job title.

    Skill keywords are matched in the job description too, because most postings that need
    the skill are titled "Software Engineer" or "Backend Developer" rather than "Java ...".
    """
    t = re.sub(r"\s+", " ", (term or "").strip().lower())
    if t in _skill_terms():
        return True
    return skill_part(t) != ""


_ROLE_SUFFIXES = {"developer", "engineer", "programmer", "dev", "consultant", "architect", "lead", "admin",
                  "administrator", "analyst", "tester"}


def skill_part(term: str) -> str:
    """The technology inside a keyword: "java" -> "java", "java developer" -> "java", "data engineer" -> ""."""
    t = re.sub(r"\s+", " ", (term or "").strip().lower())
    if t in _skill_terms():
        return t
    words = t.split()
    # "java developer", "react engineer", "salesforce admin": the skill is the point.
    if len(words) >= 2 and words[-1] in _ROLE_SUFFIXES:
        head = " ".join(words[:-1])
        if head in _skill_terms():
            return head
    return ""


@lru_cache(maxsize=1)
def _needles() -> dict[str, tuple[str, ...]]:
    """Plain lower-case strings, one of which must appear before a skill's regex is worth running."""
    out = {}
    for canon, aliases in SKILLS.items():
        if canon in _SINGLE_LETTER:
            continue
        alts = set(aliases) if canon in _ALIASES_ONLY else set(aliases) | {canon.lower()}
        out[canon] = tuple(a.lower() for a in alts)
    return out


def extract_skills(text: str) -> set[str]:
    if not text:
        return set()
    low = text.lower()
    needles = _needles()
    # A substring test is ~100x cheaper than the word-boundary regex; same result.
    return {canon for canon, pat in _compiled()
            if (canon not in needles or any(n in low for n in needles[canon])) and pat.search(text)}


MIN_SKILLS_FOR_SCORE = 3  # fewer recognised skills than this gives a misleading percentage


def score_against_resume(jd_text: str, resume_skills: set[str]) -> tuple[int | None, list[str], list[str]]:
    """Return (match %, matched skills, missing skills).

    The percentage is None when there is no resume or the JD names too few known skills to judge.
    """
    jd_skills = extract_skills(jd_text)
    matched = sorted(jd_skills & resume_skills)
    missing = sorted(jd_skills - resume_skills)
    if not resume_skills or len(jd_skills) < MIN_SKILLS_FOR_SCORE:
        return None, matched, missing
    return round(100 * len(matched) / len(jd_skills)), matched, missing
