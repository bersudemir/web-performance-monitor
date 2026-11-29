#!/bin/bash
set -euo pipefail

N="$1"
cd ~/web-performance-monitor

DIR="$HOME/final-deneyler/${N}-site-$(date -u +%Y%m%d-%H%M%S)"
mkdir -p "$DIR"

db() {
    sudo docker compose exec -T db sh -c \
    'exec psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' sh "$@"
}

git rev-parse HEAD > "$DIR/commit.txt"

db -c "COPY (SELECT * FROM sites ORDER BY id) TO STDOUT WITH CSV HEADER;" > "$DIR/siteler.csv"

echo "Isinma suresi: 65 saniye"
sleep 65

START=$(date -u +%s)
END=$((START + 600))
BASLANGIC=$(date -u -d "@$START" +%FT%TZ)
BITIS=$(date -u -d "@$END" +%FT%TZ)

printf "Site senaryosu: %s\nBaslangic UTC: %s\nBitis UTC: %s\n" \
"$N" "$BASLANGIC" "$BITIS" | tee "$DIR/zaman.txt"

printf 'UTC\tContainer\tCPU\tRAM\tNET_IO\tBLOCK_IO\tPIDS\n' > "$DIR/kaynak.tsv"

IDS=$(sudo docker compose ps -q)

for i in $(seq 0 40); do
    TARGET=$((START + i * 15))
    DELAY=$((TARGET - $(date -u +%s)))
    if [ "$DELAY" -gt 0 ]; then sleep "$DELAY"; fi

    NOW=$(date -u +%FT%TZ)

    sudo docker stats --no-stream \
    --format '{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.NetIO}}\t{{.BlockIO}}\t{{.PIDs}}' \
    $IDS | awk -v t="$NOW" '{print t "\t" $0}' >> "$DIR/kaynak.tsv"

    echo "Olcum $((i+1))/41 - $NOW"
done

sleep 30

db -c "COPY (
SELECT s.id AS site_id, s.name, s.url,
c.checked_at, c.is_up, c.status_code,
c.response_ms, c.error
FROM check_results c
JOIN sites s ON s.id = c.site_id
WHERE c.checked_at >= '$BASLANGIC'::timestamptz
AND c.checked_at < '$BITIS'::timestamptz
ORDER BY c.checked_at, c.id
) TO STDOUT WITH CSV HEADER;" > "$DIR/http-sonuclari.csv"

echo "DENEY TAMAMLANDI"
ls -lh "$DIR"
wc -l "$DIR/http-sonuclari.csv" "$DIR/kaynak.tsv"
