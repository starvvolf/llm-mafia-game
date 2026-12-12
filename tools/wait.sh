# 사용: bash tools/wait.sh <run_id> <최대초>  (끝나면 0, 아직이면 2, 실패면 1)
id=$1; lim=${2:-170}; t=0
while [ $t -lt $lim ]; do
  [ -f runs/$id.json ] && { echo DONE; exit 0; }
  if grep -q "Traceback" runs/$id.txt 2>/dev/null; then echo FAILED; tail -5 runs/$id.txt; exit 1; fi
  sleep 5; t=$((t+5))
done
echo "WAIT $(sed 's/\x1b\[[0-9;]*m//g' runs/$id.txt | grep -E 'PHASE - ROUND|판정 중|\[suggest\]' | tail -1)"
exit 2
