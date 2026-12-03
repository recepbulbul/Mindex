param([int]$Port = 8080)
$d = "C:\Users\Renicames\mindex-llm"; $exe = "$d\llama\llama-server.exe"
Start-Process $exe -WorkingDirectory $d -WindowStyle Hidden -RedirectStandardError "$d\logs\llm-$Port.log" -RedirectStandardOutput "$d\logs\llm-$Port.out" -ArgumentList '-m','Qwen3.5-9B-Q4_K_M.gguf','--alias','qwen3.5-9b-q4_k_m','--host','127.0.0.1','--port',"$Port",'-ngl','99','-c','8192','-np','1','--jinja'
