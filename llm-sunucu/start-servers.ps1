# Mindex llama sunucuları (paralel çalışma için: 25 slot x 8192 bağlam)
param([int]$Slots = 25)
$d = "C:\Users\Renicames\mindex-llm"; $exe = "$d\llama\llama-server.exe"
Start-Process $exe -WorkingDirectory $d -WindowStyle Hidden -RedirectStandardError "$d\logs\llm.log" -RedirectStandardOutput "$d\logs\llm.out" -ArgumentList '-m','Qwen3.5-9B-Q4_K_M.gguf','--alias','qwen3.5-9b-q4_k_m','--host','127.0.0.1','--port','8080','-ngl','99','-c',"$($Slots*8192)",'-np',"$Slots",'--jinja'
Start-Process $exe -WorkingDirectory $d -WindowStyle Hidden -RedirectStandardError "$d\logs\emb.log" -RedirectStandardOutput "$d\logs\emb.out" -ArgumentList '-m','Qwen3-Embedding-0.6B-Q8_0.gguf','--alias','Qwen/Qwen3-Embedding-0.6B','--host','127.0.0.1','--port','8081','-ngl','99','-c','32768','-np','8','--embedding'
