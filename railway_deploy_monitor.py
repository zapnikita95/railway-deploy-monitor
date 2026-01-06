#!/usr/bin/env python3
"""
Мониторинг деплоев Railway с автоматическим уведомлением при ошибках
При падении деплоя захватывает ошибку и отправляет уведомление
Версия для деплоя на Railway
"""
import os
import sys
import time
import json
import requests
from datetime import datetime
from typing import Optional, Dict, List, Tuple
from pathlib import Path

# Конфигурация
RAILWAY_API_URL = "https://backboard.railway.com/graphql/v2"
RAILWAY_TOKEN = os.getenv("RAILWAY_TOKEN")
PROJECT_ID = os.getenv("RAILWAY_PROJECT_ID")
SERVICE_ID = os.getenv("RAILWAY_SERVICE_ID")
CHECK_INTERVAL = int(os.getenv("RAILWAY_CHECK_INTERVAL", "60"))
LOG_CONTEXT_BEFORE = int(os.getenv("RAILWAY_LOG_CONTEXT_BEFORE", "30"))
LOG_CONTEXT_AFTER = int(os.getenv("RAILWAY_LOG_CONTEXT_AFTER", "50"))

# Telegram уведомления
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# Файл для хранения последнего проверенного деплоя
STATE_FILE = Path("/tmp/.railway_deploy_monitor_state.json")

# Директория для хранения логов деплоев
LOGS_DIR = Path("/tmp/.railway_deploy_logs")
LOGS_DIR.mkdir(exist_ok=True)


class RailwayMonitor:
    def __init__(self):
        if not RAILWAY_TOKEN:
            raise ValueError(
                "❌ RAILWAY_TOKEN не установлен!\n"
                "Установите переменную окружения RAILWAY_TOKEN"
            )
        self.headers = {
            "Authorization": f"Bearer {RAILWAY_TOKEN}",
            "Content-Type": "application/json"
        }
        self.last_deploy_id = self.load_state()
        self.use_cache = True
    
    def load_state(self) -> Optional[str]:
        """Загружает ID последнего проверенного деплоя"""
        if STATE_FILE.exists():
            try:
                with open(STATE_FILE, 'r') as f:
                    state = json.load(f)
                    return state.get('last_deploy_id')
            except Exception as e:
                print(f"⚠️  Ошибка загрузки состояния: {e}")
        return None
    
    def save_state(self, deploy_id: str):
        """Сохраняет ID последнего проверенного деплоя"""
        try:
            with open(STATE_FILE, 'w') as f:
                json.dump({'last_deploy_id': deploy_id}, f)
        except Exception as e:
            print(f"⚠️  Ошибка сохранения состояния: {e}")
    
    def get_project_id(self) -> Optional[str]:
        """Получает ID проекта, если не указан"""
        if PROJECT_ID:
            return PROJECT_ID
        
        queries = [
            """
            query {
                me {
                    projects {
                        edges {
                            node {
                                id
                                name
                            }
                        }
                    }
                }
            }
            """,
            """
            query {
                projects {
                    edges {
                        node {
                            id
                            name
                        }
                    }
                }
            }
            """
        ]
        
        for query in queries:
            try:
                response = requests.post(
                    RAILWAY_API_URL,
                    json={"query": query},
                    headers=self.headers,
                    timeout=10
                )
                response.raise_for_status()
                data = response.json()
                
                if 'errors' in data:
                    if query == queries[-1]:
                        print(f"❌ Ошибка API: {data['errors']}")
                    continue
                
                projects = data.get('data', {}).get('me', {}).get('projects', {}).get('edges', [])
                if not projects:
                    projects = data.get('data', {}).get('projects', {}).get('edges', [])
                
                if not projects:
                    if query == queries[-1]:
                        print("❌ Проекты не найдены")
                    continue
                
                if len(projects) == 1:
                    project_id = projects[0]['node']['id']
                    print(f"✅ Найден проект: {projects[0]['node']['name']} ({project_id})")
                    return project_id
                else:
                    print("📋 Найдено несколько проектов:")
                    for i, edge in enumerate(projects, 1):
                        print(f"  {i}. {edge['node']['name']} ({edge['node']['id']})")
                    print("\nУстановите RAILWAY_PROJECT_ID для выбора проекта")
                    return projects[0]['node']['id']
                    
            except requests.exceptions.RequestException as e:
                if query == queries[-1]:
                    print(f"❌ Ошибка при получении проектов: {e}")
                    if hasattr(e, 'response') and e.response is not None:
                        print(f"   Статус: {e.response.status_code}")
                        print(f"   Ответ: {e.response.text[:200]}")
                continue
            except Exception as e:
                if query == queries[-1]:
                    print(f"❌ Неожиданная ошибка: {e}")
                continue
        
        return None
    
    def get_deployments(self, project_id: str, limit: int = 10) -> List[Dict]:
        """Получает список последних деплоев"""
        queries = [
            {
                "query": """
                query($projectId: ID!) {
                    project(id: $projectId) {
                        deployments(first: %d) {
                            edges {
                                node {
                                    id
                                    status
                                    createdAt
                                    meta
                                    service {
                                        id
                                        name
                                    }
                                }
                            }
                        }
                    }
                }
                """ % limit,
                "variables": {"projectId": project_id}
            },
            {
                "query": """
                query($projectId: String!) {
                    project(id: $projectId) {
                        deployments(first: %d) {
                            edges {
                                node {
                                    id
                                    status
                                    createdAt
                                    meta
                                    service {
                                        id
                                        name
                                    }
                                }
                            }
                        }
                    }
                }
                """ % limit,
                "variables": {"projectId": project_id}
            }
        ]
        
        for query_config in queries:
            try:
                query = query_config["query"]
                variables = query_config["variables"]
                payload = {"query": query, "variables": variables}
                
                response = requests.post(
                    RAILWAY_API_URL,
                    json=payload,
                    headers=self.headers,
                    timeout=10
                )
                
                if response.status_code != 200:
                    if query_config == queries[-1]:
                        print(f"❌ Ошибка HTTP {response.status_code}: {response.text[:500]}")
                    continue
                
                data = response.json()
                
                if 'errors' in data:
                    if query_config == queries[-1]:
                        print(f"❌ Ошибка GraphQL: {json.dumps(data['errors'], indent=2)}")
                    continue
                
                project_data = data.get('data', {}).get('project', {})
                if project_data:
                    deployments_connection = project_data.get('deployments', {})
                    edges = deployments_connection.get('edges', [])
                    deployments = [edge.get('node', {}) for edge in edges if edge.get('node')]
                
                if deployments:
                    return deployments
                elif query_config == queries[-1]:
                    print(f"⚠️  Деплои не найдены.")
                    
            except requests.exceptions.RequestException as e:
                if query_config == queries[-1]:
                    print(f"❌ Ошибка при получении деплоев: {e}")
                continue
            except Exception as e:
                if query_config == queries[-1]:
                    print(f"❌ Неожиданная ошибка: {e}")
                continue
        
        return []
    
    def get_deployment_logs(self, deployment_id: str, use_cache: bool = True) -> Optional[str]:
        """Получает логи деплоя. Сначала проверяет файл, затем API"""
        log_file = LOGS_DIR / f"{deployment_id}.log"
        log_json_file = LOGS_DIR / f"{deployment_id}.json"
        
        if use_cache and log_json_file.exists():
            try:
                with open(log_json_file, 'r', encoding='utf-8') as f:
                    raw_logs_data = json.load(f)
                
                if raw_logs_data:
                    processed_logs = self._process_logs_from_api_response(raw_logs_data)
                    if processed_logs:
                        return processed_logs
            except json.JSONDecodeError:
                try:
                    with open(log_file, 'r', encoding='utf-8') as f:
                        raw_logs = f.read()
                    if raw_logs.strip():
                        return self._process_logs_from_text(raw_logs)
                except:
                    pass
            except Exception as e:
                print(f"⚠️  Ошибка чтения файла, получаю через API: {e}")
        
        print(f"🌐 Получаю логи через API для деплоя {deployment_id[:8]}...")
        raw_logs_data, processed_logs = self._get_deployment_logs_from_api(deployment_id)
        
        if raw_logs_data:
            try:
                with open(log_json_file, 'w', encoding='utf-8') as f:
                    json.dump(raw_logs_data, f, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"⚠️  Не удалось сохранить логи в файл: {e}")
        
        return processed_logs
    
    def _get_deployment_logs_from_api(self, deployment_id: str) -> Tuple[Optional[List[Dict]], Optional[str]]:
        """Получает логи деплоя через API"""
        queries = [
            # Вариант 1: через deployment с ID
            {
                "query": """
                query($deploymentId: ID!) {
                    deployment(id: $deploymentId) {
                        logs {
                            message
                            timestamp
                        }
                    }
                }
                """,
                "variables": {"deploymentId": deployment_id}
            },
            # Вариант 2: через deployment с String
            {
                "query": """
                query($deploymentId: String!) {
                    deployment(id: $deploymentId) {
                        logs {
                            message
                            timestamp
                        }
                    }
                }
                """,
                "variables": {"deploymentId": deployment_id}
            },
            # Вариант 3: через deploymentLogs
            {
                "query": """
                query($deploymentId: String!) {
                    deploymentLogs(deploymentId: $deploymentId) {
                        logs {
                            message
                            timestamp
                        }
                    }
                }
                """,
                "variables": {"deploymentId": deployment_id}
            },
            # Вариант 4: через deployment с edges/node (если логи тоже используют такую структуру)
            {
                "query": """
                query($deploymentId: ID!) {
                    deployment(id: $deploymentId) {
                        logs {
                            edges {
                                node {
                                    message
                                    timestamp
                                }
                            }
                        }
                    }
                }
                """,
                "variables": {"deploymentId": deployment_id}
            }
        ]
        
        for query_config in queries:
            try:
                query = query_config["query"]
                variables = query_config["variables"]
                
                response = requests.post(
                    RAILWAY_API_URL,
                    json={"query": query, "variables": variables},
                    headers=self.headers,
                    timeout=15
                )
                
                if response.status_code != 200:
                    if query_config == queries[-1]:
                        print(f"⚠️  Ошибка HTTP {response.status_code} при получении логов: {response.text[:500]}")
                    continue
                
                data = response.json()
                
                if 'errors' in data:
                    if query_config == queries[-1]:
                        print(f"⚠️  Ошибка GraphQL при получении логов: {json.dumps(data['errors'], indent=2)[:500]}")
                    continue
                
                # Пробуем разные варианты структуры ответа
                logs = data.get('data', {}).get('deploymentLogs', {}).get('logs', [])
                if not logs:
                    deployment_data = data.get('data', {}).get('deployment', {})
                    if deployment_data:
                        logs = deployment_data.get('logs', [])
                        # Если логи в формате edges/node
                        if not logs and isinstance(deployment_data.get('logs'), dict):
                            logs_edges = deployment_data.get('logs', {}).get('edges', [])
                            logs = [edge.get('node', {}) for edge in logs_edges if edge.get('node')]
                
                if logs:
                    processed = self._process_logs_from_api_response(logs)
                    return (logs, processed)
                    
            except requests.exceptions.RequestException as e:
                if query_config == queries[-1]:
                    print(f"⚠️  Ошибка при получении логов: {e}")
                    if hasattr(e, 'response') and e.response is not None:
                        print(f"   Статус: {e.response.status_code}")
                        print(f"   Ответ: {e.response.text[:500]}")
                continue
            except Exception as e:
                if query_config == queries[-1]:
                    print(f"⚠️  Неожиданная ошибка при получении логов: {e}")
                continue
        
        return (None, None)
    
    def _process_logs_from_api_response(self, logs: List[Dict]) -> str:
        """Обрабатывает логи из API ответа"""
        all_logs = []
        error_indices = []
        
        for idx, log in enumerate(logs):
            message = log.get('message', '')
            timestamp = log.get('timestamp', '')
            formatted_log = f"[{timestamp}] {message}"
            all_logs.append(formatted_log)
            
            msg_lower = message.lower()
            if any(keyword in msg_lower for keyword in [
                'error', 'failed', 'exception', 'traceback', 
                'fatal', 'err', 'fail', 'cannot', 'unable',
                'module not found', 'import error', 'syntax error',
                'attribute error', 'type error', 'value error',
                'key error', 'index error', 'name error'
            ]):
                error_indices.append(idx)
        
        return self._extract_logs_with_context(all_logs, error_indices)
    
    def _process_logs_from_text(self, raw_logs: str) -> str:
        """Обрабатывает логи из текстового файла"""
        lines = raw_logs.strip().split('\n')
        all_logs = []
        error_indices = []
        
        for idx, line in enumerate(lines):
            if not line.strip():
                continue
            
            all_logs.append(line)
            
            line_lower = line.lower()
            if any(keyword in line_lower for keyword in [
                'error', 'failed', 'exception', 'traceback', 
                'fatal', 'err', 'fail', 'cannot', 'unable',
                'module not found', 'import error', 'syntax error',
                'attribute error', 'type error', 'value error',
                'key error', 'index error', 'name error'
            ]) or '❌' in line:
                error_indices.append(idx)
        
        return self._extract_logs_with_context(all_logs, error_indices)
    
    def _extract_logs_with_context(self, all_logs: List[str], error_indices: List[int]) -> str:
        """Извлекает логи с контекстом вокруг ошибок"""
        if not all_logs:
            return ""
        
        if error_indices:
            first_error_idx = max(0, min(error_indices) - LOG_CONTEXT_BEFORE)
            last_error_idx = min(len(all_logs), max(error_indices) + LOG_CONTEXT_AFTER)
            
            context_logs = all_logs[first_error_idx:last_error_idx]
            
            result_logs = []
            for i, log_line in enumerate(context_logs):
                actual_idx = first_error_idx + i
                if actual_idx in error_indices:
                    clean_line = log_line.replace('❌', '').strip()
                    result_logs.append(f"❌ {clean_line}")
                else:
                    result_logs.append(f"   {log_line}")
            
            return "\n".join(result_logs)
        else:
            return "\n".join(all_logs[-100:])
    
    def send_telegram_notification(self, header: str, logs: Optional[str]):
        """Отправляет уведомление в Telegram"""
        if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
            return False
        
        MAX_MESSAGE_LENGTH = 4000
        MAX_LOG_LENGTH = MAX_MESSAGE_LENGTH - len(header) - 100
        
        try:
            url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
            
            payload = {
                "chat_id": TELEGRAM_CHAT_ID,
                "text": header,
                "parse_mode": "HTML"
            }
            response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
            
            if not logs:
                return True
            
            if len(logs) <= MAX_LOG_LENGTH:
                log_message = f"📋 <b>Логи с ошибками (с контекстом):</b>\n<pre>{logs}</pre>"
                payload = {
                    "chat_id": TELEGRAM_CHAT_ID,
                    "text": log_message,
                    "parse_mode": "HTML"
                }
                response = requests.post(url, json=payload, timeout=10)
                response.raise_for_status()
                return True
            
            log_lines = logs.split('\n')
            current_chunk = []
            current_length = 0
            part_num = 1
            
            for line in log_lines:
                line_length = len(line) + 1
                header_length = len(f"📋 <b>Логи (часть {part_num}):</b>\n<pre></pre>")
                
                if current_length + line_length + header_length > MAX_MESSAGE_LENGTH and current_chunk:
                    chunk_text = '\n'.join(current_chunk)
                    log_message = f"📋 <b>Логи (часть {part_num}):</b>\n<pre>{chunk_text}</pre>"
                    
                    payload = {
                        "chat_id": TELEGRAM_CHAT_ID,
                        "text": log_message,
                        "parse_mode": "HTML"
                    }
                    response = requests.post(url, json=payload, timeout=10)
                    response.raise_for_status()
                    part_num += 1
                    
                    current_chunk = [line]
                    current_length = line_length
                else:
                    current_chunk.append(line)
                    current_length += line_length
            
            if current_chunk:
                chunk_text = '\n'.join(current_chunk)
                log_message = f"📋 <b>Логи (часть {part_num}):</b>\n<pre>{chunk_text}</pre>"
                
                payload = {
                    "chat_id": TELEGRAM_CHAT_ID,
                    "text": log_message,
                    "parse_mode": "HTML"
                }
                response = requests.post(url, json=payload, timeout=10)
                response.raise_for_status()
            
            return True
            
        except Exception as e:
            print(f"⚠️  Ошибка отправки в Telegram: {e}")
            return False
    
    def format_error_message(self, deployment: Dict, logs: Optional[str]) -> Tuple[str, Optional[str]]:
        """Форматирует сообщение об ошибке"""
        service_name = deployment.get('service', {}).get('name', 'Unknown')
        deploy_id = deployment.get('id', 'Unknown')
        created_at = deployment.get('createdAt', 'Unknown')
        
        header = f"""🚨 <b>Railway Deploy Failed</b>

📦 <b>Сервис:</b> {service_name}
🆔 <b>Deploy ID:</b> {deploy_id}
⏰ <b>Создан:</b> {created_at}"""
        
        return (header, logs)
    
    def test_connection(self) -> bool:
        """Тестирует подключение к Railway API"""
        test_query = {"query": "query { __typename }"}
        
        try:
            response = requests.post(
                RAILWAY_API_URL,
                json=test_query,
                headers=self.headers,
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                if 'data' in data:
                    return True
        except:
            pass
        
        return False
    
    def check_deployments(self):
        """Проверяет статус деплоев"""
        project_id = self.get_project_id()
        if not project_id:
            print("❌ Не удалось получить ID проекта")
            return
        
        if not hasattr(self, '_connection_tested'):
            if self.test_connection():
                print("✅ Подключение к Railway API успешно")
            self._connection_tested = True
        
        deployments = self.get_deployments(project_id, limit=5)
        if not deployments:
            return
        
        for deployment in deployments:
            deploy_id = deployment.get('id')
            status = deployment.get('status', '').upper()
            
            if deploy_id == self.last_deploy_id:
                break
            
            if status in ['FAILED', 'CRASHED', 'TIMED_OUT']:
                print(f"🚨 Обнаружен упавший деплой: {deploy_id}")
                print(f"   Статус: {status}")
                
                logs = self.get_deployment_logs(deploy_id, use_cache=self.use_cache)
                
                header, logs_text = self.format_error_message(deployment, logs)
                
                full_message = header
                if logs_text:
                    full_message += f"\n\n📋 Логи с ошибками (с контекстом):\n{logs_text}"
                else:
                    full_message += "\n\n⚠️ Логи недоступны"
                
                print(full_message)
                
                if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
                    if self.send_telegram_notification(header, logs_text):
                        print("✅ Уведомление отправлено в Telegram")
                    else:
                        print("⚠️  Не удалось отправить уведомление в Telegram")
                
                self.save_state(deploy_id)
                return deploy_id
            
            elif status == 'SUCCESS':
                if not self.last_deploy_id:
                    self.save_state(deploy_id)
        
        if not self.last_deploy_id:
            latest_deploy = deployments[0]
            self.save_state(latest_deploy.get('id'))
    
    def run_monitor(self, continuous: bool = True):
        """Запускает мониторинг"""
        print("=" * 60)
        print("🔍 Railway Deploy Monitor")
        print("=" * 60)
        print(f"Интервал проверки: {CHECK_INTERVAL} сек")
        print(f"Проект ID: {PROJECT_ID or 'автоопределение'}")
        print(f"Telegram уведомления: {'✅' if TELEGRAM_BOT_TOKEN else '❌'}")
        print("=" * 60 + "\n")
        
        if continuous:
            print("🔄 Запущен непрерывный мониторинг\n")
            try:
                while True:
                    self.check_deployments()
                    time.sleep(CHECK_INTERVAL)
            except KeyboardInterrupt:
                print("\n\n⏹️  Мониторинг остановлен")
        else:
            self.check_deployments()


def main():
    """Главная функция"""
    try:
        monitor = RailwayMonitor()
        monitor.run_monitor(continuous=True)
    except ValueError as e:
        print(e)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Критическая ошибка: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()

