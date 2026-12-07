"""Curated, public interview notes served by the reference tool."""

import math
import re
from collections import Counter

NOTES = (
    ('RRF-01', 'RRF 多路召回融合', 'rrf、倒数排名、混合检索、关键词召回、排名融合',
     'RRF 使用在各召回列表里的名次，而不是直接合并不同检索器的原始分数。某一路在排名 r 的贡献为 '
     '1/(k+r)，有权重时乘该路权重。用同一候选 ID 去重并累加贡献，未被某路召回时该路贡献为零。',
     '例如 k=60，A 在两路均排第 2，得 2/62；B 只在一路排第 1，得 1/61。因此 A 排在 B 前。'),
    ('MCP-01', 'MCP 工具发现与调用', 'mcp、工具发现、工具调用、tools/list、tools/call',
     '应用中的 MCP 客户端负责连接服务并完成初始化。通过 tools/list 获得工具名称、描述和输入 schema；'
     '模型返回结构化工具请求后，应用调用 tools/call，并把工具结果交给下一次模型推理。',
     '模型提出查询城市天气。应用校验参数并调用已授权的天气服务，再把返回的天气数据作为工具消息传回。'),
    ('AGENT-01', 'LangChain、LangGraph 与运行时控制', 'langchain、langgraph、agent、工具循环、checkpoint',
     'LangChain 提供模型、消息和工具集成。LangGraph 用节点、边和共享状态编排流程，'
     '可通过条件边在模型与工具之间循环。轮数和重复签名限制由应用执行；断点恢复需要持久化检查点。',
     '模型产生 tool_calls 后走工具节点；工具结果回到模型节点，模型给出最终回答后结束。'),
    ('WORKFLOW-01', 'Workflow、ReAct 与先规划后执行', 'workflow、react、plan-and-execute、编排、规划',
     'Workflow 由应用定义步骤和分支。ReAct 在动作后读取观察结果，再决定下一步。'
     'Plan-and-Execute 先制定多步骤计划，再逐步执行，必要时重规划。',
     '固定日报适合预定义流程；线索不明确的检索适合逐步选择；跨多个依赖的调研适合先列计划。'),
    ('VECTOR-01', '向量检索与 pgvector 选型', '向量数据库、pgvector、postgresql、hnsw、余弦、embedding',
     '文本块和查询应进入同一向量空间。余弦相似度比较方向；HNSW 通过分层近邻图缩小候选搜索范围。'
     'pgvector 让向量与关系数据同库，可结合 SQL 和元数据筛选，容量和延迟需要实测。',
     '查税法时先约束适用地区及有效期，再在合格证据中选接近查询的条款。'),
    ('RERANK-01', '候选重排与代价', 'rerank、reranker、重排、交叉编码器、召回',
     '召回从大规模语料中缩小候选集，重排提升候选排序质量。交叉编码器可以联合输入查询和一个候选片段，'
     '输出相关性分数。逐候选打分有延迟代价，召回漏掉的证据无法靠重排找回来。',
     '先召回 30 个候选，再用重排选择最相关的 5 条进入上下文。'),
    ('RAG-01', 'RAG 故障分段定位', 'rag、检索、证据、引用、命中、分段排查',
     '先确认正确证据是否被召回，再检查重排保留、上下文拼接与截断，最后检查生成是否忠实使用证据。'
     '证据命中率和最终答案正确率应分别度量。',
     '正确法规位于候选第 10，但只取前 5 送模型，应检查排序和截断。'),
    ('VALIDITY-01', '法规版本与适用日期', '法规、时效性、版本、生效、过滤、过期、失效',
     '入库保存适用范围、版本、生效日期和失效日期。以用户问题的目标日期为准筛出适用版本，'
     '再排序并提供出处。历史问题可能需要当前已失效、当时仍有效的版本。',
     '用户问去年政策时，用去年对应的日期过滤，避免拿今年生效的版本解释去年。'),
    ('SSE-01', 'SSE 的方向与场景', 'sse、http、websocket、流式、yield、长连接',
     'SSE 是服务器通过 HTTP 响应连续发送事件，适合进度和逐段文本。客户端的输入一般用单独请求；'
     '持续、双向的数据交换可以用 WebSocket。HTTP 状态码 200 只说明连接建立，应用事件仍要表示完成或错误。',
     '复盘页先收到 Trace ID 和进行中状态，完成后收到讲解与实际检索到的来源。'),
    ('VERIFY-01', 'AI 辅助改代码的验证', '代码审查、ai写代码、ai 写代码、回归、验证、排错',
     '先把坏例写成可复现输入和预期结果，审查修改涉及的边界，再验证原问题和邻近行为。'
     '接口返回成功不能替代业务正确性验证；模型和工具的断言应检查实际结果及副作用。',
     '发现评分超时丢答案时，构造超时验证已保存答案，再用相同提交标识验证重试不会重复入库。'),
    ('TRACE-01', 'Trace 与 Span 的排障方法', 'trace、span、观测、可观测、耗时、超时、追踪',
     'Trace 对应一次请求；Span 描述其中一次模型、工具、MCP 或检索操作的耗时和状态。'
     '判断工具慢时需区分连接、执行和上游等待，业务是否正确还需检查结果本身。',
     '追问很慢且检索 Span 很短时，应对比模型调用耗时，而不是盲目调整检索配置。'),
)


def _terms(text):
    for part in re.findall(r'[a-z0-9]+|[\u3400-\u9fff]+', text.casefold()):
        if part[0].isascii() or len(part) == 1:
            yield part
        else:
            yield from (part[index:index + 2] for index in range(len(part) - 1))


INDEX = [Counter(_terms(' '.join((title, aliases, explanation, example))))
         for _, title, aliases, explanation, example in NOTES]
AVERAGE_LENGTH = sum(map(Counter.total, INDEX)) / len(INDEX)
DOCUMENT_FREQUENCIES = Counter(term for document in INDEX for term in document)


def search_references(query, *, limit=3):
    terms = set(_terms(query))
    ranked = []
    for index, document in enumerate(INDEX):
        length_factor = 1.2 * (0.25 + 0.75 * document.total() / AVERAGE_LENGTH)
        score = sum(
            math.log1p((len(INDEX) - DOCUMENT_FREQUENCIES[term] + 0.5)
                       / (DOCUMENT_FREQUENCIES[term] + 0.5))
            * (document[term] * 2.2) / (document[term] + length_factor)
            for term in terms & document.keys()
        )
        if score > 0:
            ranked.append((score, index))
    references = []
    for _, index in sorted(ranked, key=lambda row: (-row[0], row[1]))[:limit]:
        key, title, _, explanation, example = NOTES[index]
        references.append({'id': key, 'title': title, 'excerpt': explanation, 'example': example})
    return references
