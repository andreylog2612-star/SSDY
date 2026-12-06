import os, sys, httpx, time

# Импортируем readline для нормальной работы Backspace и стрелок (на Windows нужен pyreadline3)
try:
    import readline
except ImportError:
    pass # Если библиотеки нет, будет обычный ввод, но мы добавим защиту

BASE = os.getenv("SERVER_URL", "http://localhost:8000")

def main():
    print("Movie RAG. Введите запрос (пустая строка — выход).")
    
    # Увеличиваем таймаут, так как Qwen может думать долго
    with httpx.Client(timeout=180) as c:
        
        # Ждем сервер
        for _ in range(30):
            try:
                if c.get(f"{BASE}/health").status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(2)
        else:
            print("Сервер недоступен")
            return

        while True:
            try:
                # Очищаем буфер ввода перед новым запросом (защита от мусора)
                sys.stdout.flush()
                
                # Используем обычный input, но с флагом flush
                q = input("\n> ").strip()
                
            except KeyboardInterrupt:
                print("\nВыход...")
                break
            except EOFError:
                break
                
            if not q:
                break
            
            # Индикатор загрузки
            print("Поиск и генерация ответа... (пожалуйста, подождите)")
            
            try:
                # Отправляем запрос на поиск
                r = c.post(f"{BASE}/search", json={"query": q, "top_k": 3, "use_llm": True})
                
                if r.status_code != 200:
                    print(f"Ошибка сервера: {r.status_code} {r.text}")
                    continue
                    
                data = r.json()

                # Выводим ответ от LLM
                if data.get("answer"):
                    print("\n[LLM-ответ]\n" + data["answer"])

                # Выводим фильмы
                print("\n[Топ фильмов]")
                for i, m in enumerate(data["results"], 1):
                    print(f"{i}. {m['title']} ({m['year']}) — {m['genre']} | score={m['score']:.3f}")
                    print(f"   {m['description']}")
                    
            except httpx.TimeoutException:
                print("\n[Ошибка] Нейросеть отвечает слишком долго (таймаут).")
            except Exception as e:
                print(f"\n[Ошибка клиента] {e}")

if __name__ == "__main__":
    main()