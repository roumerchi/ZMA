
### Companies Examples
|Company|CIK number| SEC Accession number |
|---|---|----------------------|
|Intel|0000050863| 0000050863-26-000191 |
|Walmart|000010416| 0000104169-26-000102 |

### Suggested Risk Categories

| Category                   | Includes                                             |
|----------------------------|------------------------------------------------------|
| Financial                  | Debts, liquidity, cash flows, credit risks           |
| Operational                | Production, supplies, infrastructure, personnel      |
| Market                     | Competition, demand, prices, market conditions       |
| Regulatory & Legal         | Legislation, litigation, fines                       |
| Geopolitical               | Sanctions, trade restrictions, political instability |
| Cybersecurity & Technology | Cyber attacks, data leaks, technology failures       |


### Pipeline

1) SEC Loader - Загрузка 10-Q и извлечение метаданных
2) Chunker - Разделение отчёта на фрагменты
3) Qwen — Risk Classification - Анализ каждого чанка, выявление рисков
4) Risk Aggregator - Объединение дубликатов и формирование профиля компании
5) Embedder + Qdrant - Векторы + метаданные классификации в payload
6) Risk Analysis - Поиск, сравнение, исследование рисков компании


### структура папок

- data/analysis - результаты ai анализа
- data/parsed - обработаные json
- data/uploads - оригинальные файлы


### 10-Q File Structure

| Part    | Item | Название                                                    |
|---------|------|-------------------------------------------------------------|
| Part I	 | 1	   | Financial Statements                                        |
| Part I	 | 2	   | Management's Discussion and Analysis                        |
| Part I	 | 3	   | Quantitative and Qualitative Disclosures About Market Risk  |
| Part I	 | 4	   | Controls and Procedures                                     |
| Part II | 	1	  | Legal Proceedings                                           |
| Part II | 	1A	 | Risk Factors                                                |
| Part II | 	2	  | Unregistered Sales of Equity Securities and Use of Proceeds |
| Part II | 	3	  | Defaults Upon Senior Securities                             |
| Part II | 	4	  | Mine Safety Disclosures                                     |
| Part II | 	5	  | Other Information                                           |
| Part II | 	6	  | Exhibits                                                    |


### Описание секций

Part 1 - Financial Information

- part_i_item_1 financial statements
Финансовая отчётность: баланс, отчёт о прибылях и убытках, движение денежных средств, изменения капитала и примечания
- part_i_item_2 management discussion analysis
MD&A — анализ финансовых результатов руководством, динамика выручки, расходов, ликвидности и денежных потоков
- part_i_item_3 market risk
Информация о рыночных рисках: процентные ставки, валютные риски, инвестиции и другие финансовые риски
- part_i_item_4 controls procedures
Внутренний контроль финансовой отчётности и процедуры раскрытия информации

