# Mindex tek seed çalışması için: 5 LLM sunucusu (8080, 8090-8093) + embedding (8081)
$Ports = 8080,8090,8091,8092,8093
$d = "C:\Users\Renicames\mindex-llm"; $exe = "$d\llama\llama-server.exe"
foreach ($p in $Ports) { Start-Process $exe -WorkingDirectory $d -WindowStyle Hidden -RedirectStandardError "$d\logs\llm-$p.log" -RedirectStandardOutput "$d\logs\llm-$p.out" -ArgumentList '-m','Qwen3.5-9B-Q4_K_M.gguf','--alias','qwen3.5-9b-q4_k_m','--host','127.0.0.1','--port',"$p",'-ngl','99','-c','8192','-np','1','--jinja' }
Start-Process $exe -WorkingDirectory $d -WindowStyle Hidden -RedirectStandardError "$d\logs\emb.log" -RedirectStandardOutput "$d\logs\emb.out" -ArgumentList '-m','Qwen3-Embedding-0.6B-Q8_0.gguf','--alias','Qwen/Qwen3-Embedding-0.6B','--host','127.0.0.1','--port','8081','-ngl','99','-c','32768','-np','8','--embedding'
