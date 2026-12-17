-- Демонстрация защиты от двойного бронирования (PostgreSQL). Выполните в двух сессиях psql.
-- Сессия A:
BEGIN;
SELECT id FROM equipment WHERE id = 1 FOR UPDATE;          -- блокирует строку прибора
-- проверка конфликтов:
SELECT 1 FROM reservations WHERE equipment_id = 1 AND status IN ('pending','approved')
  AND start_time < '2030-01-10 12:00' AND end_time > '2030-01-10 10:00';
INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status, created_at)
VALUES (3, 1, '2030-01-10 10:00', '2030-01-10 12:00', 'pending', now());
-- Сессия B в это время: тот же SELECT ... FOR UPDATE ждёт, пока A не завершит транзакцию.
COMMIT;
-- После COMMIT сессия B увидит бронь A, проверка конфликта найдёт строку, и B откажет (409 в API).

-- Последний рубеж: даже без блокировки EXCLUDE-ограничение не даст вставить пересекающуюся бронь:
INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status, created_at)
VALUES (2, 1, '2030-01-10 11:00', '2030-01-10 13:00', 'pending', now());
-- ERROR: conflicting key value violates exclusion constraint "ex_reservations_no_overlap"
ROLLBACK;
