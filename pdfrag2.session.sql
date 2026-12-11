
SELECT 
    label,
    pages,
    CASE WHEN original_text LIKE '%10명%' THEN '있음' ELSE '없음' END AS 원본텍스트_10명,
    CASE WHEN summary LIKE '%10명%' THEN '있음' ELSE '없음' END AS 요약_10명
FROM pdf_chunks
ORDER BY id;
