# Local multimodal regression fixtures

使用Python3.12解析环境运行`scripts/create_scamcheck_fixtures.py`生成作者构造样例；不含真实用户、诈骗私信或受限公共数据。生成时保存SHA256与标准句。

基础内容只有一个“测试招聘收费”情景，PNG/PDF/DOCX/PPTX/XLSX/EML/QR等不是多个独立诈骗场景。Office/PDF生成可能包含时间元数据，重新生成文件Hash可能不同，复现应保留当次manifest和输出。

风险规则、未知、否定收费、更正、跨用户权限、Prompt注入权限边界等工程用例在backend/web/test_scamcheck.py。它们是回归，不是独立盲测集。未来收集合法样本后按来源/情景分组，冻结独立测试集再运行。
