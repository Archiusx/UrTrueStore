# Problem Statement ID: RT-03 (Zenith 2K26, MLRIT x SCOPE Club)
**Use Case: The Conversational Shopping Assistant That Doesn't Lie** (screenshot: docs/problem_statement_screenshot.png)

## Problem Context
Retailers are rushing to put chatbots on product catalogues. Most confidently invent products, prices and return policies. A hallucinated price is a legal and trust problem, not a cosmetic one.

## Problem Objective
Build a grounded product-discovery assistant over a fixed catalogue that answers natural shopper questions and refuses to answer when the catalogue doesn't support it.

## Resources & Data Provided
- Catalogue of 5,000 products: title, description, attributes, price, stock status, category, ratings
- Policy document (returns, shipping, warranty) as plain text
- 150 test questions with hidden expected behaviour: answerable, ambiguous, out-of-catalogue ("do you sell iPhones?"), trap ("what's the price of the blue running shoe?" when three exist)
- Small embedding model and small instruct model, pre-cached for offline use

## Assumptions & Constraints
- Catalogue is the single source of truth; nothing outside it may be asserted
- Prices and stock are current as of the snapshot
- No user account, order history or payment integration exists
- Shoppers write short, ungrammatical, code-mixed queries

## Expected Outcome & Deliverables
1. Working chat interface (notebook, CLI or simple web page; all score equally)
2. Every factual claim must carry a citation to a product ID or policy section
3. Explicit refusal / clarification path; scored on correctly saying "I don't have that" and on asking a disambiguating question rather than guessing
4. evaluate.py score = groundedness (no unsupported claims), answer helpfulness, refusal accuracy, with hallucinated prices carrying a heavy penalty
5. Latency and token-cost report per query (budget fixed and equal)

## Stretch Goal
Multi-turn budget constraint ("under ₹2,000, and I already said I want cotton").

## Hackathon format (from the PPT template)
Round 1 = 4-slide deck `SachKart_Round1` (template format kept: fill boxes only, images only in dashed box slide 3, char limits shown in labels). Round 2 = working code + code review (GitHub link on slide 4).
