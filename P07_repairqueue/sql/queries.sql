-- Q1
SELECT t.TicketID, d.Model, p.PartName, t.QuantityNeeded, 
        p.StockQty,  t.QuantityNeeded - p.StockQty AS MissingQty
FROM tickets t 
JOIN devices d 
    ON t.DeviceID = d.DeviceID
JOIN parts p
    ON t.PartCode = p.PartCode
WHERE t.QuantityNeeded > p.StockQty
ORDER BY MissingQty DESC, t.TicketID;

-- Q2
SELECT d.DeviceType, COUNT(*) AS TicketCount,
        SUM(CASE WHEN t.Priority = 'Urgent' THEN 1 
                ELSE 0 END) AS UrgentCount, 
        SUM(t.QuantityNeeded * p.UnitCostHUF) AS PartCostHUF
FROM tickets t
JOIN devices d
    ON t.DeviceID = d.DeviceID
JOIN parts p
    ON t.PartCode = p.PartCode
GROUP BY d.DeviceType
ORDER BY d.DeviceType;

-- Q3
SELECT d.Model, d.Department, COUNT(*) AS TicketCount, 
        MIN(t.OpenedDate) AS FirstOpened, 
        MAX(t.OpenedDate) AS LastOpened
FROM tickets t
JOIN devices d
    ON t.DeviceID = d.DeviceID
GROUP BY d.DeviceID, d.Model
HAVING COUNT(*) > 3
ORDER BY TicketCount DESC, d.Model, d.DeviceID;

-- Q4
SELECT d.OSProduct, d.OSRelease, COUNT(*) AS TicketCount, 
        COUNT(c.CaseID) AS CaseCount, 
        SUM(CASE WHEN c.Severity = 'High' THEN 1 
                ELSE 0 END) AS HighCaseCount
FROM tickets t
JOIN devices d
    ON t.DeviceID = d.DeviceID
LEFT JOIN cases c
    ON t.TicketID = c.CaseID
GROUP BY d.OSProduct, d.OSRelease
ORDER BY d.OSProduct, d.OSRelease;

-- Q5
WITH history AS(
    SELECT d.DeviceID, d.Model, t.TicketID, t.OpenedDate,
            LAG(t.OpenedDate) OVER (PARTITION BY d.DeviceID
                                    ORDER BY t.OpenedDate, t.TicketID) AS PreviousOpened
    FROM tickets t
    JOIN devices d 
        ON t.DeviceID = d.DeviceID                                    
)
SELECT DeviceID, Model, TicketID, OpenedDate, PreviousOpened,
        CAST(julianday(OpenedDate) - julianday(PreviousOpened) AS INTEGER) AS DaysSincePrevious
FROM history
WHERE PreviousOpened IS NOT NULL
ORDER BY DeviceID, OpenedDate, TicketID;

-- PRECISION
WITH judged AS (
    SELECT f.RuleID, f.ReasonCode,
           CASE
               WHEN r.ReviewDecision IS NULL
                    OR r.ReviewDecision NOT IN ('Confirmed', 'FalsePositive') THEN 'Excluded'
               WHEN rc.CaseID IS NOT NULL THEN 'Confirmed'
               ELSE 'NotConfirmed'
           END AS Outcome
    FROM flags f
    LEFT JOIN reviews r
        ON r.CaseID = f.RecordID
    LEFT JOIN review_codes rc
        ON rc.CaseID = f.RecordID AND rc.ReasonCode = f.ReasonCode
)
SELECT RuleID, ReasonCode,
       COUNT(*) AS Flags,
       SUM(Outcome = 'Confirmed') AS Confirmed,
       SUM(Outcome = 'NotConfirmed') AS NotConfirmed,
       SUM(Outcome = 'Excluded') AS Excluded,
       ROUND(1.0 * SUM(Outcome = 'Confirmed')
             / NULLIF(SUM(Outcome <> 'Excluded'), 0), 2) AS Precision
FROM judged
GROUP BY RuleID, ReasonCode
ORDER BY RuleID;