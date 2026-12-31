"""English guide clusters — shared by guides/build_guides.py (English hub pages)
and build.py (llms-en.txt, sitemap, api/v1/guides-en.json).

Every English guide (lang == "en") belongs to exactly one cluster.
The first six clusters are the high buying-intent research sets; the rest are
secondary clusters so that all 1,246 English guides are reachable from the hub.
"""
import re

CLUSTERS = [
    {
        "id": "gpu-cloud",
        "title": "AI & GPU Cloud Pricing",
        "short": "GPU cloud pricing",
        "high_intent": True,
        "blurb": "GPU cloud hourly rates in Seoul and globally — H100, H200, B200 and B300 per-GPU-hour prices, neoclouds, hyperscaler GPU VMs, serverless GPU, VRAM sizing, inference cost per million tokens, cluster networking and 3-year TCO.",
        "featured": [
            "en-korea-gpu-cloud-seoul-h100-b300-pricing-2026",
            "en-h100-vs-b200-vs-b300-llm-inference-cost-per-million-tokens-2026",
            "en-neocloud-gpu-pricing-coreweave-nebius-lambda-crusoe-together-2026",
            "en-serverless-llm-inference-provider-pricing-groq-cerebras-together-fireworks-deepinfra-2026",
            "en-gpu-vram-sizing-llm-inference-weights-kv-cache-quantization-2026",
            "en-aws-ec2-gpu-instance-pricing-p6-b300-p5-g6e-capacity-blocks-2027",
            "en-google-cloud-gpu-vm-pricing-a4-a3-ultra-g4-dws-2027",
            "en-azure-gpu-vm-pricing-nd-h100-h200-gb200-2027",
            "en-oracle-cloud-oci-gpu-pricing-h100-h200-b200-b300-2027",
            "en-single-gpu-pod-korea-h100-b300-per-minute-2027",
            "en-b300-gpu-cluster-seoul-contract-checklist-infiniband-hourly-2027",
            "en-gpu-cloud-spot-vs-reserved-vs-on-demand-interruption-savings-2026",
            "en-cheapest-gpu-for-llm-inference-a100-l40s-h100-h200-mi300x-2026",
            "en-runpod-serverless-pricing-flex-active-workers-endpoints-2027",
        ],
    },
    {
        "id": "llm-api",
        "title": "LLM API Pricing & Routing",
        "short": "LLM API pricing",
        "high_intent": True,
        "blurb": "Per-million-token prices for Claude, GPT, Gemini, Grok, Mistral, Cohere and open-weight models (DeepSeek, Qwen, Kimi, GLM), prompt caching, batch and flex tiers, rate limits, LLM routers and gateways, Korean LLM APIs, and multimodal API pricing (image, video, voice, OCR, search).",
        "featured": [
            "en-claude-vs-gpt-vs-gemini-api-price-per-million-tokens-2026",
            "en-openai-anthropic-gemini-api-usage-tiers-rate-limits-2026",
            "en-anthropic-openai-prompt-caching-cost-math-hit-rate-2026",
            "en-multi-llm-router-api-gateway-comparison-2026",
            "en-aws-bedrock-vs-azure-ai-foundry-vs-vertex-ai-pricing-2026",
            "en-open-weight-llm-api-pricing-kimi-glm-qwen-minimax-deepseek-2026",
            "en-chinese-llm-api-pricing-qwen-doubao-deepseek-kimi-glm-2027",
            "en-llm-api-price-history-2023-2027-cost-decline-2027",
            "en-bizrouter-vs-openrouter-korea-llm-router-krw-tax-invoice-2027",
            "en-korean-llm-api-pricing-hyperclova-upstage-solar-exaone-2026",
            "en-llm-rate-limit-429-retry-fallback-architecture-2026",
            "en-llm-api-sla-uptime-credits-openai-anthropic-google-bedrock-2027",
            "en-openai-flex-vs-fast-vs-batch-processing-pricing-2026",
            "en-web-search-api-pricing-tavily-exa-brave-serper-perplexity-2027",
        ],
    },
    {
        "id": "coding-agents",
        "title": "AI Coding Agents & Developer Tools",
        "short": "AI coding agents",
        "high_intent": True,
        "blurb": "Claude Code, Codex, Cursor, Copilot and Windsurf plan and token costs, AI code review, code sandboxes, agent frameworks and managed agent platforms, browser and computer-use agents, LLM eval and observability pricing.",
        "featured": [
            "en-ai-coding-plans-claude-code-codex-cursor-copilot-2027",
            "en-ai-coding-agent-token-cost-benchmarks-2026",
            "en-ai-coding-agent-headless-cli-automation-2026",
            "en-ai-code-review-pricing-coderabbit-greptile-graphite-qodo-2027",
            "en-enterprise-ai-code-assistant-pricing-tabnine-sourcegraph-cody-2027",
            "en-ai-agent-code-sandbox-pricing-e2b-daytona-modal-cloudflare-vercel-2026",
            "en-ai-app-builders-lovable-bolt-replit-v0-pricing-2026",
            "en-managed-agent-platforms-pricing-bedrock-agentcore-azure-foundry-vertex-agent-engine-2027",
            "en-ai-agent-framework-hosting-pricing-langgraph-crewai-mastra-2026",
            "en-browser-agent-infrastructure-pricing-browserbase-steel-browser-use-hyperbrowser-2026",
            "en-llm-eval-observability-pricing-langsmith-langfuse-braintrust-arize-2027",
            "en-computer-use-agent-api-pricing-claude-openai-gemini-2027",
        ],
    },
    {
        "id": "rag-vector",
        "title": "RAG, Vector Databases & Embeddings",
        "short": "RAG & vector DB",
        "high_intent": True,
        "blurb": "RAG architecture and total cost of ownership, vector database pricing (pgvector, Qdrant, Pinecone, Zilliz, Weaviate, Turbopuffer, S3 Vectors), embedding and rerank API prices, managed RAG services, GraphRAG and enterprise AI search.",
        "featured": [
            "en-rag-hybrid-search-bm25-reranker-pgvector-qdrant-2026",
            "en-vector-db-pgvector-vs-qdrant-vs-turbopuffer-cost-2026",
            "en-managed-vector-database-pricing-pinecone-zilliz-weaviate-qdrant-2027",
            "en-embedding-rerank-api-pricing-cost-per-million-tokens-2026",
            "en-enterprise-rag-total-cost-ownership-1m-documents-2026",
            "en-managed-rag-as-a-service-pricing-vectara-ragie-llamacloud-pinecone-2027",
            "en-amazon-s3-vectors-bedrock-knowledge-bases-pricing-2027",
            "en-graphrag-knowledge-graph-database-pricing-neo4j-aura-memgraph-neptune-2027",
            "en-document-parsing-api-pricing-llamaparse-reducto-unstructured-chunkr-2026",
            "en-enterprise-ai-search-glean-coveo-elastic-vertex-ai-search-pricing-2026",
            "en-embedding-model-migration-reembedding-cost-2027",
            "en-ai-agent-memory-pricing-mem0-zep-letta-2027",
        ],
    },
    {
        "id": "mcp",
        "title": "MCP & Agent Discovery (llms.txt)",
        "short": "MCP & agent discovery",
        "high_intent": True,
        "blurb": "Model Context Protocol vs A2A, MCP tool-definition token overhead, MCP code execution, remote MCP server hosting, enterprise MCP authentication, the MCP registry, and llms.txt / agent-readable documentation.",
        "featured": [
            "en-mcp-vs-a2a-agent-interoperability-protocol-2026",
            "en-mcp-tool-definition-token-overhead-cost-2026",
            "en-llms-txt-vs-llms-full-txt-vs-mcp-agent-discovery-2026",
            "en-ai-readable-docs-mcp-llms-txt-migration-playbook-2027",
            "en-mcp-code-execution-tool-search-token-savings-2027",
            "en-mcp-registry-server-directories-discovery-2027",
            "en-remote-mcp-server-hosting-platform-comparison-2026",
            "en-enterprise-mcp-server-authentication-oauth-2-1-sso-gateway-2026",
            "en-claude-agent-skills-vs-mcp-subagents-token-cost-2027",
            "en-ai-readable-knowledge-base-llms-txt-mcp-wisdombase-gitbook-mintlify-2026",
        ],
    },
    {
        "id": "b2b-saas",
        "title": "B2B & Productivity SaaS Pricing",
        "short": "B2B SaaS pricing",
        "high_intent": True,
        "blurb": "Per-seat and usage prices for business software — CRM, HR and payroll, accounting, video conferencing, workspace email, SSO, project management, analytics, SEO, ecommerce, design and AI meeting tools — priced for real team sizes.",
        "featured": [
            "en-crm-hubspot-salesforce-attio-pipedrive-pricing-2026",
            "en-hris-payroll-bamboohr-rippling-gusto-paylocity-pricing-2026",
            "en-accounting-software-quickbooks-xero-freshbooks-wave-pricing-2026",
            "en-video-conferencing-zoom-meet-teams-whereby-pricing-2026",
            "en-business-email-hosting-google-workspace-microsoft365-zoho-fastmail-pricing-2026",
            "en-iam-sso-okta-jumpcloud-onelogin-entra-id-pricing-2026",
            "en-airtable-coda-baserow-grist-nocodb-pricing-2026",
            "en-pmo-work-management-asana-monday-smartsheet-wrike-pricing-2026",
            "en-product-analytics-mixpanel-amplitude-posthog-pricing-2026",
            "en-seo-tools-ahrefs-semrush-moz-keyword-pricing-2026",
            "en-ecommerce-platform-shopify-woocommerce-bigcommerce-pricing-2026",
            "en-design-tools-figma-sketch-penpot-lunacy-pricing-2026",
            "en-note-taking-apps-notion-obsidian-evernote-onenote-pricing-2026",
            "en-ai-meeting-notes-otter-fireflies-granola-notta-pricing-2026",
        ],
    },
    {
        "id": "korea-market",
        "title": "Korea Market Entry: APIs, Compliance & Payments",
        "short": "Korea APIs & compliance",
        "high_intent": False,
        "blurb": "Korean identity, payment, tax invoice, e-commerce and messaging APIs, PIPA and security checklists, labour and withholding rules, public data APIs and Korea-region cloud billing for foreign SaaS and AI teams.",
        "featured": [
            "en-korea-bank-identity-payment-apis-saas-guide-2026",
            "en-korea-business-registration-kyb-api-guide-2026",
            "en-korea-tax-invoice-vat-api-guide-2026",
            "en-korea-alimtalk-sms-api-guide-2026",
            "en-korea-pipa-compliance-checklist-foreign-saas-2026",
            "en-korea-ecommerce-seller-api-guide-2026",
        ],
    },
    {
        "id": "cloud-dev",
        "title": "Cloud Infrastructure & Developer Platform Pricing",
        "short": "Cloud & dev platforms",
        "high_intent": False,
        "blurb": "Cloud storage and egress, managed databases, Kubernetes, CI/CD, observability, auth, email and SMS APIs, payments and fraud tools — metered developer infrastructure priced at real usage levels.",
        "featured": [
            "en-cloud-egress-cost-ai-apps-aws-gcp-azure-cloudflare-r2-2026",
            "en-managed-postgres-neon-supabase-aurora-serverless-v2-2026",
            "en-transactional-email-api-pricing-resend-postmark-sendgrid-mailgun-ses-2027",
            "en-ai-app-auth-pricing-workos-clerk-auth0-stytch-descope-2027",
            "en-error-tracking-apm-pricing-sentry-datadog-new-relic-grafana-2027",
            "en-ci-cd-pricing-github-actions-gitlab-circleci-buildkite-depot-2027",
        ],
    },
    {
        "id": "finance-legal",
        "title": "US Finance, Legal, Insurance & Tax Costs",
        "short": "US finance & legal",
        "high_intent": False,
        "blurb": "US consumer and business costs — attorney and settlement fees, insurance premiums, tax software, credit and lending rates, business formation and compliance deadlines — with state-by-state figures.",
        "featured": [
            "en-dui-lawyer-cost-fines-license-sr22-2026",
            "en-personal-injury-settlement-attorney-fee-2026",
            "en-medicare-supplement-medigap-cost-2026",
            "en-llc-vs-s-corp-tax-savings-payroll-cost-2026",
            "en-sales-tax-nexus-economic-nexus-state-thresholds-2026",
            "en-heloc-home-equity-rates-cost-2026",
        ],
    },
    {
        "id": "other",
        "title": "Other English Guides (Travel, Consumer & AI Governance)",
        "short": "Other guides",
        "high_intent": False,
        "blurb": "Korea travel and transit for visitors, consumer cloud storage pricing, EU AI Act and ISO 42001 governance, agentic payment protocols and other standalone English guides.",
        "featured": [
            "en-incheon-airport-arrival-k-eta-ses-esim-tax-refund-2027",
            "en-korea-transit-tmoney-climate-card-naver-map-foreigners-2027",
            "en-eu-ai-act-gpai-compliance-checklist-2026-2027",
            "en-iso-42001-ai-management-system-certification-cost-2026",
            "en-cloud-storage-google-one-icloud-dropbox-onedrive-pricing-2026",
            "en-agentic-payment-protocols-x402-ap2-acp-mpp-comparison-2026",
        ],
    },
]

# Ordered rules — first match wins (checked only for English guides).
_RULES = [
    ("mcp", r"(^|-)mcp(-|$)|(^|-)a2a(-|$)|agent-interoperability|llms-txt|agent-discovery|agent-skills"),
    ("rag-vector", r"rag(-|$)|-rag-|graphrag|vector|embedding|rerank|knowledge-graph|enterprise-ai-search|document-parsing|ai-agent-memory"),
    ("coding-agents", r"coding-agent|ai-coding|claude-code|codex|cursor|copilot|windsurf|aider|ai-code-review|ai-code-assistant|code-review|code-sandbox|ai-app-builders|vibe-coded|agent-framework|managed-agent-platforms|computer-use|deep-research|browser-agent|ai-test-automation|llm-eval|eval-observability|llm-gateway-observability|agent-observability|always-on-ai-agent|copilot-studio|ai-chatbot-widget|ai-customer-service-agent|ml-experiment-tracking|ai-red-teaming|llm-as-judge|ai-agent-observability"),
    ("gpu-cloud", r"(^|-)gpu|gpu-|h100|h200|b200|b300|vram|hbm|vllm|sglang|tensorrt|neocloud|mi355|mi300|trainium|(^|-)tpu|kv-cache|ttft|tpot|nvlink|infiniband|quantiz|speculative-decoding|prefill|decode-disaggregation|moe-inference|8xb300|local-llm|dgx-spark|mac-studio|strix-halo|llamacpp|cpu-inference|multi-lora|lora-qlora|dedicated-llm-deployment|hugging-face|sagemaker-ai|ai-data-center|sovereign-ai|confidential-gpu|ai-finops|gpu-power|power-cost|serverless-inference|serverless-llm-inference|modal-pricing|runpod|fal-ai|european-gpu-cloud|cloudflare-workers-ai|bedrock-gemini-provisioned|nvidia-ai-enterprise|nvidia-nim|karpenter-gpu|dra-gpu|inference-extension|vercel-ai-gateway|colocation-power"),
    ("llm-api", r"llm-api|multi-llm|llm-rate|llm-structured|llm-gateway|llm-fine|llm-distillation|llm-batch|llm-spend|llm-moderation|llm-as-|llm-gateway|openai|anthropic|gemini|claude|(^|-)gpt|gpt-|xai|grok|mistral|cohere|bedrock|vertex-ai|azure-ai-foundry|prompt-cach|prompt-compression|tokenizer|token-pricing|token-cost|rate-limit|429|structured-output|reasoning-model|(^|-)router|open-weight|long-context|finetun|fine-tuning|semantic-cache|semantic-model-routing|ai-image-generation|ai-video-generation|ai-music|speech-to-text|document-ocr|receipt-invoice-ocr|ai-translation|ai-avatar|3d-generation|background-removal|realtime-voice|ai-phone|twilio-conversationrelay|web-search-api|web-crawl|proxy-network|synthetic-data|small-language-model|cost-per-ai-task|korean-tokenizer|korean-llm|korea-llm-api|model-retirement|multimodal-input|ai-content-detection"),
]

# Explicit tweaks where the slug-based rules pick a worse home.
_OVERRIDES = {
    "en-dockerfile-paas-korea-onpod-vs-railway-render-fly-io-2026": "cloud-dev",
    "en-korea-llm-inference-latency-seoul-tokyo-us-region-2026": "gpu-cloud",
    "en-sse-streaming-llm-proxy-timeout-korea-paas-2027": "cloud-dev",
    "en-managed-postgres-korea-tax-invoice-pricing-2027": "cloud-dev",
    "en-managed-redis-korea-onpod-upstash-elasticache-pricing-2027": "cloud-dev",
    "en-korea-transit-tmoney-climate-card-naver-map-foreigners-2027": "other",
    "en-eu-ai-act-gpai-compliance-checklist-2026-2027": "other",
    "en-iso-42001-ai-management-system-certification-cost-2026": "other",
    "en-epa-clean-air-clean-water-penalty-2026": "other",
    "en-cloud-storage-google-one-icloud-dropbox-onedrive-pricing-2026": "other",
    "en-incheon-airport-arrival-k-eta-ses-esim-tax-refund-2027": "other",
    "en-fire-department-rms-first-due-eso-fire-vector-solutions-2026": "b2b-saas",
    "en-personal-finance-apps-ynab-monarch-copilot-rocket-money-pricing-2026": "b2b-saas",
    "en-hipaa-breach-notification-ocr-penalty-2026": "finance-legal",
    "en-cost-per-ai-task-benchmark-support-rag-coding-2027": "llm-api",
    "en-cloudflare-workers-ai-pricing-neurons-vectorize-d1-2027": "gpu-cloud",
    "en-cohere-api-pricing-command-a-embed-rerank-2027": "llm-api",
    "en-agentic-payment-protocols-x402-ap2-acp-mpp-comparison-2026": "other",
    "en-managed-ray-pricing-anyscale-coiled-databricks-2027": "gpu-cloud",
    "en-prompt-management-pricing-promptlayer-langfuse-promptfoo-2027": "llm-api",
    "en-embedded-analytics-pricing-cube-metabase-embeddable-power-bi-2027": "b2b-saas",
    "en-customer-data-platform-pricing-segment-rudderstack-tealium-2027": "b2b-saas",
    "en-subscription-analytics-pricing-chartmogul-baremetrics-profitwell-2027": "b2b-saas",
    "en-ai-video-dubbing-pricing-elevenlabs-rask-heygen-2027": "llm-api",
    "en-ai-ugc-ad-pricing-creatify-arcads-icon-2027": "llm-api",
    "en-ai-agent-builder-pricing-lindy-botpress-voiceflow-gumloop-2027": "coding-agents",
}

_BY_ID = {c["id"]: c for c in CLUSTERS}


def cluster_id(g):
    """Cluster id for an English guide dict (needs 'slug' and 'cat')."""
    slug = g.get("slug", "")
    if slug in _OVERRIDES:
        return _OVERRIDES[slug]
    for cid, pat in _RULES:
        if re.search(pat, slug):
            return cid
    cat = g.get("cat", "")
    if cat == "공공데이터" or "korea" in slug:
        return "korea-market"
    if cat == "업무·생산성":
        return "b2b-saas"
    if cat in ("AI·개발", "웹 개발"):
        return "cloud-dev"
    if cat in ("금융·안전", "세금·절세"):
        return "finance-legal"
    return "other"


def get(cid):
    return _BY_ID.get(cid, _BY_ID["other"])


def one_line(desc, n=170):
    """First sentence of a description, trimmed to a single line."""
    d = re.sub(r"<[^>]+>", "", desc or "")
    d = re.sub(r"\s+", " ", d).strip()
    if not d:
        return ""
    m = re.search(r"^(.{40,}?[.!?])(\s|$)", d)
    s = m.group(1) if m and len(m.group(1)) <= n else d
    if len(s) > n:
        cut = s[:n]
        if " " in cut:
            cut = cut[:cut.rfind(" ")]
        s = cut.rstrip(".,;:") + "…"
    return s
