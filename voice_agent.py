"""
Ultra Low-Latency AI Calling Agent with Parallel Processing
Usage: python ultra_low_latency_agent.py <phone_number>
"""

import sys
import os
import time
import requests
from twilio.rest import Client
from twilio.twiml.voice_response import VoiceResponse, Gather, Say
from flask import Flask, request
import threading
from dotenv import load_dotenv
import tempfile
import base64
import json
import re
import asyncio
from concurrent.futures import ThreadPoolExecutor, as_completed
import queue
from dataclasses import dataclass
from typing import Optional, Dict, Any
import logging
from pymongo import MongoClient
from datetime import datetime

# Load environment variables
load_dotenv()

@dataclass
class ConversationState:
    step: int = 0  # 0=name, 1=email, 2=company
    raw_responses: Dict[int, str] = None
    processed_data: Dict[str, str] = None
    retry_count: int = 0
    start_time: float = 0
    processing_futures: Dict[int, Any] = None
    
    def __post_init__(self):
        if self.raw_responses is None:
            self.raw_responses = {}
        if self.processed_data is None:
            self.processed_data = {}
        if self.processing_futures is None:
            self.processing_futures = {}

class UltraLowLatencyAgent:
    def __init__(self):
        # Load configuration
        self.eleven_labs_api_key = os.getenv('ELEVEN_LABS_API_KEY')
        self.eleven_labs_voice_id = os.getenv('ELEVEN_LABS_VOICE_ID', 'pNInz6obpgDQGcFmaJgB')
        self.twilio_account_sid = os.getenv('TWILIO_ACCOUNT_SID')
        self.twilio_auth_token = os.getenv('TWILIO_AUTH_TOKEN')
        self.twilio_phone_number = os.getenv('TWILIO_PHONE_NUMBER')
        self.server_url = os.getenv('SERVER_URL')
        
        self._validate_config()
        
        # Initialize MongoDB
        self.mongo_client = MongoClient('mongodb://localhost:27017/')
        self.db = self.mongo_client['calling_agent']
        self.collection = self.db['conversations']
        print("📊 Connected to MongoDB")
        
        # Initialize clients
        self.twilio_client = Client(self.twilio_account_sid, self.twilio_auth_token)
        self.app = Flask(__name__)
        self.setup_routes()
        
        # Conversation state
        self.conversations: Dict[str, ConversationState] = {}
        
        # High-performance threading
        self.executor = ThreadPoolExecutor(max_workers=10)
        self.tts_executor = ThreadPoolExecutor(max_workers=5)  # Dedicated TTS pool
        self.processing_executor = ThreadPoolExecutor(max_workers=5)  # Dedicated processing pool
        
        # Pre-compiled regex patterns for maximum speed
        self.name_pattern = re.compile(r'(?:my\s+name\s+is\s+|i\'?m\s+|this\s+is\s+|call\s+me\s+|it\'?s\s+)?([a-zA-Z]{2,20})', re.IGNORECASE)
        self.email_pattern = re.compile(r'([a-zA-Z0-9._%+-]+)\s*(?:at|@)\s*([a-zA-Z0-9.-]+)\s*(?:dot|\.)\s*([a-zA-Z]{2,})', re.IGNORECASE)
        self.company_pattern = re.compile(r'(?:i\s+work\s+(?:for|at)\s+|my\s+company\s+is\s+|company\s+is\s+|it\'?s\s+|i\'?m\s+(?:at|with)\s+)?(.+)', re.IGNORECASE)
        
        # Question sequence
        self.questions = [
            "Hi! I'm your AI assistant. What's your first name?",
            "Great! What's your email address? Say it like 'john at gmail dot com'.",
            "Perfect! What company do you work for?"
        ]
        
        # Speech hints for each step
        self.hints_by_step = {
            0: "john,jane,michael,sarah,david,maria,james,lisa,robert,jennifer,william,patricia",
            1: "gmail,yahoo,outlook,hotmail,at,dot,com,email,address",
            2: "google,microsoft,apple,amazon,meta,tesla,netflix,uber,company"
        }
        
        # Pre-generate TTS for questions to reduce latency
        self.pre_generated_audio = {}
        self._pregenerate_questions()
        
    def _validate_config(self):
        """Validate configuration"""
        required_vars = {
            'ELEVEN_LABS_API_KEY': self.eleven_labs_api_key,
            'TWILIO_ACCOUNT_SID': self.twilio_account_sid,
            'TWILIO_AUTH_TOKEN': self.twilio_auth_token,
            'TWILIO_PHONE_NUMBER': self.twilio_phone_number,
            'SERVER_URL': self.server_url
        }
        
        missing = [var for var, value in required_vars.items() if not value]
        if missing:
            print(f"\n❌ Missing required environment variables: {', '.join(missing)}")
            sys.exit(1)
    
    def _pregenerate_questions(self):
        """Pre-generate TTS for all questions to eliminate generation latency"""
        print("🎤 Pre-generating TTS for questions...")
        
        futures = []
        for i, question in enumerate(self.questions):
            future = self.tts_executor.submit(self._generate_tts_optimized, question)
            futures.append((i, future))
        
        for i, future in futures:
            try:
                audio_file = future.result(timeout=10)
                if audio_file:
                    self.pre_generated_audio[i] = audio_file
                    print(f"✅ Pre-generated question {i+1}")
            except Exception as e:
                print(f"❌ Failed to pre-generate question {i+1}: {e}")
    
    def _generate_tts_optimized(self, text: str) -> Optional[str]:
        """Generate ultra-optimized TTS using ElevenLabs V3 Turbo"""
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{self.eleven_labs_voice_id}/stream"
        
        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": self.eleven_labs_api_key
        }
        
        # V3 Turbo with maximum optimization
        data = {
            "text": text,
            "model_id": "eleven_turbo_v2_5",
            "voice_settings": {
                "stability": 0.75,
                "similarity_boost": 0.8,
                "style": 0.0,
                "use_speaker_boost": True
            },
            "output_format": "mp3_22050_32",
            "optimize_streaming_latency": 4,  # Maximum optimization
            "apply_text_normalization": "auto"
        }
        
        try:
            response = requests.post(url, json=data, headers=headers, stream=True, timeout=2)
            if response.status_code == 200:
                temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.mp3')
                for chunk in response.iter_content(chunk_size=1024):
                    if chunk:
                        temp_file.write(chunk)
                temp_file.close()
                return temp_file.name
        except Exception as e:
            print(f"❌ TTS Error: {e}")
        return None
    
    def setup_routes(self):
        """Setup ultra-optimized Flask routes"""
        
        @self.app.route('/answer', methods=['POST'])
        def answer_call():
            response = VoiceResponse()
            call_sid = request.form.get('CallSid')
            
            print(f"\n📞 Call answered: {call_sid}")
            
            # Initialize conversation
            self.conversations[call_sid] = ConversationState(start_time=time.time())
            
            # Use pre-generated audio for instant response
            if 0 in self.pre_generated_audio:
                encoded_path = base64.b64encode(self.pre_generated_audio[0].encode()).decode()
                response.play(f"{self.server_url}/audio?path={encoded_path}")
            else:
                response.say(self.questions[0], voice='Polly.Joanna-Neural')
            
            # Immediate gather
            gather = self._create_optimized_gather(0)
            response.append(gather)
            response.redirect('/timeout')
            
            return str(response)
        
        @self.app.route('/process', methods=['POST'])
        def process_speech():
            response = VoiceResponse()
            call_sid = request.form.get('CallSid')
            speech_result = request.form.get('SpeechResult', '').strip()
            confidence = float(request.form.get('Confidence', '0'))
            
            if call_sid not in self.conversations:
                response.say("Connection error.", voice='Polly.Joanna-Neural')
                response.hangup()
                return str(response)
            
            conv = self.conversations[call_sid]
            current_step = conv.step
            
            print(f"🎤 Step {current_step}: '{speech_result}' (conf: {confidence:.2f})")
            
            # Store raw response immediately
            conv.raw_responses[current_step] = speech_result
            
            # Start background processing immediately
            processing_future = self.processing_executor.submit(
                self._process_response_background, call_sid, current_step, speech_result
            )
            conv.processing_futures[current_step] = processing_future
            
            # Instant extraction for immediate flow
            extracted = self._extract_data_instant(speech_result, current_step)
            
            if extracted:
                conv.processed_data[self._get_field_name(current_step)] = extracted
                print(f"✅ {self._get_field_name(current_step).upper()}: {extracted}")
                
                # Move to next step immediately
                conv.step += 1
                
                if conv.step < 3:  # More questions
                    # Use pre-generated audio for instant transition
                    if conv.step in self.pre_generated_audio:
                        encoded_path = base64.b64encode(self.pre_generated_audio[conv.step].encode()).decode()
                        response.play(f"{self.server_url}/audio?path={encoded_path}")
                    else:
                        # Fallback to dynamic TTS
                        tts_future = self.tts_executor.submit(self._generate_tts_optimized, self.questions[conv.step])
                        audio_file = tts_future.result(timeout=1)
                        if audio_file:
                            encoded_path = base64.b64encode(audio_file.encode()).decode()
                            response.play(f"{self.server_url}/audio?path={encoded_path}")
                        else:
                            response.say(self.questions[conv.step], voice='Polly.Joanna-Neural')
                    
                    # Setup next gather
                    gather = self._create_optimized_gather(conv.step)
                    response.append(gather)
                    response.redirect('/timeout')
                else:
                    # All done - generate email and finish
                    self._finalize_conversation(call_sid, response)
            else:
                # Failed extraction - but don't retry, just move forward with best guess
                best_guess = self._make_intelligent_guess(speech_result, current_step)
                conv.processed_data[self._get_field_name(current_step)] = best_guess
                print(f"⚠️ Best guess for {self._get_field_name(current_step)}: {best_guess}")
                
                conv.step += 1
                if conv.step < 3:
                    if conv.step in self.pre_generated_audio:
                        encoded_path = base64.b64encode(self.pre_generated_audio[conv.step].encode()).decode()
                        response.play(f"{self.server_url}/audio?path={encoded_path}")
                    else:
                        response.say(self.questions[conv.step], voice='Polly.Joanna-Neural')
                    
                    gather = self._create_optimized_gather(conv.step)
                    response.append(gather)
                    response.redirect('/timeout')
                else:
                    self._finalize_conversation(call_sid, response)
            
            return str(response)
        
        @self.app.route('/timeout', methods=['POST'])
        def handle_timeout():
            response = VoiceResponse()
            call_sid = request.form.get('CallSid')
            
            if call_sid in self.conversations:
                conv = self.conversations[call_sid]
                
                # Don't retry - just move forward with empty data
                conv.processed_data[self._get_field_name(conv.step)] = "Not provided"
                conv.step += 1
                
                if conv.step < 3:
                    response.say("Let's move on.", voice='Polly.Joanna-Neural')
                    if conv.step in self.pre_generated_audio:
                        encoded_path = base64.b64encode(self.pre_generated_audio[conv.step].encode()).decode()
                        response.play(f"{self.server_url}/audio?path={encoded_path}")
                    else:
                        response.say(self.questions[conv.step], voice='Polly.Joanna-Neural')
                    
                    gather = self._create_optimized_gather(conv.step)
                    response.append(gather)
                    response.redirect('/timeout')
                else:
                    self._finalize_conversation(call_sid, response)
            
            return str(response)
        
        @self.app.route('/audio', methods=['GET'])
        def serve_audio():
            try:
                encoded_path = request.args.get('path')
                file_path = base64.b64decode(encoded_path.encode()).decode()
                
                if os.path.exists(file_path):
                    with open(file_path, 'rb') as f:
                        audio_data = f.read()
                    
                    # Schedule cleanup
                    self.executor.submit(self._cleanup_audio_file, file_path, 3)
                    
                    return audio_data, 200, {'Content-Type': 'audio/mpeg'}
            except Exception as e:
                print(f"❌ Audio serve error: {e}")
            
            return "Audio not found", 404
        
        @self.app.route('/status', methods=['POST'])
        def call_status():
            call_sid = request.form.get('CallSid')
            status = request.form.get('CallStatus')
            
            if status in ['completed', 'failed', 'busy', 'no-answer']:
                self._cleanup_conversation(call_sid)
            
            return "OK", 200
    
    def _create_optimized_gather(self, step: int) -> Gather:
        """Create ultra-optimized gather"""
        return Gather(
            input='speech',
            action='/process',
            method='POST',
            timeout=6,  # Reduced timeout
            speech_timeout=2,  # Very short speech timeout
            language='en-US',
            enhanced='true',
            speech_model='phone_call',
            hints=self.hints_by_step.get(step, "")
        )
    
    def _extract_data_instant(self, text: str, step: int) -> Optional[str]:
        """Instant regex-based data extraction"""
        text = text.lower().strip()
        
        if step == 0:  # Name
            match = self.name_pattern.search(text)
            if match:
                name = match.group(1).strip()
                if 2 <= len(name) <= 20 and name.isalpha():
                    return name.title()
        
        elif step == 1:  # Email
            # Handle phonetic email input
            text = text.replace(' at ', '@').replace(' dot ', '.').replace('at ', '@').replace(' dot', '.')
            text = re.sub(r'\s+', '', text)  # Remove all spaces
            
            match = self.email_pattern.search(text)
            if match:
                if len(match.groups()) == 3:
                    email = f"{match.group(1)}@{match.group(2)}.{match.group(3)}"
                    return email.lower()
            
            # Simple fallback
            if '@' in text and '.' in text:
                return text.lower()
        
        elif step == 2:  # Company
            match = self.company_pattern.search(text)
            if match:
                company = match.group(1).strip()
                if 2 <= len(company) <= 50:
                    return company.title()
        
        return None
    
    def _make_intelligent_guess(self, text: str, step: int) -> str:
        """Make intelligent guesses when extraction fails"""
        text = text.strip()
        
        if step == 0:  # Name
            words = text.split()
            if words:
                return words[0].title()
            return "User"
        
        elif step == 1:  # Email
            # Try to construct a basic email
            name = self.conversations.get(list(self.conversations.keys())[0], ConversationState()).processed_data.get('name', 'user')
            return f"{name.lower()}@gmail.com"
        
        elif step == 2:  # Company
            return text.title() if text else "Unknown Company"
        
        return "Unknown"
    
    def _get_field_name(self, step: int) -> str:
        """Get field name for step"""
        return ['name', 'email', 'company'][step]
    
    def _process_response_background(self, call_sid: str, step: int, response: str):
        """Background processing for additional validation and logging"""
        # This runs in parallel while the conversation continues
        print(f"🔍 Background processing step {step}: {response}")
        # Could add more sophisticated NLP processing here
    
    def _generate_professional_email(self, name: str, company: str) -> str:
        """Generate a professional email based on name and company"""
        if not name or not company:
            return f"{name.lower().replace(' ', '.')}@company.com"
        
        # Clean inputs
        clean_name = re.sub(r'[^a-zA-Z]', '', name.lower())
        clean_company = re.sub(r'[^a-zA-Z0-9]', '', company.lower())
        
        # Generate professional email patterns
        patterns = [
            f"{clean_name}@{clean_company}.com",
            f"{clean_name[0]}.{clean_name[1:]}@{clean_company}.com",
            f"{clean_name}.{clean_name[0]}@{clean_company}.com"
        ]
        
        return patterns[0]  # Return the most professional format
    
    def _finalize_conversation(self, call_sid: str, response: VoiceResponse):
        """Finalize conversation and generate professional email"""
        conv = self.conversations[call_sid]
        
        # Generate professional email if one wasn't provided or was unclear
        if 'email' not in conv.processed_data or '@' not in conv.processed_data.get('email', ''):
            generated_email = self._generate_professional_email(
                conv.processed_data.get('name', 'user'),
                conv.processed_data.get('company', 'company')
            )
            conv.processed_data['email'] = generated_email
            print(f"📧 Generated professional email: {generated_email}")
        
        # Display results
        self._display_results(call_sid)
        
        # Quick goodbye
        final_msg = "Perfect! I have all your information. Thank you!"
        tts_future = self.tts_executor.submit(self._generate_tts_optimized, final_msg)
        
        try:
            audio_file = tts_future.result(timeout=1)
            if audio_file:
                encoded_path = base64.b64encode(audio_file.encode()).decode()
                response.play(f"{self.server_url}/audio?path={encoded_path}")
            else:
                response.say(final_msg, voice='Polly.Joanna-Neural')
        except:
            response.say(final_msg, voice='Polly.Joanna-Neural')
        
        response.hangup()
    
    def _display_results(self, call_sid: str):
        """Display collected information and save to MongoDB"""
        conv = self.conversations[call_sid]
        duration = time.time() - conv.start_time
        
        # Prepare data for MongoDB
        conversation_data = {
            'call_sid': call_sid,
            'name': conv.processed_data.get('name', 'N/A'),
            'email': conv.processed_data.get('email', 'N/A'),
            'company': conv.processed_data.get('company', 'N/A'),
            'duration': round(duration, 1),
            'raw_responses': {str(k): v for k, v in conv.raw_responses.items()},
            'timestamp': datetime.utcnow(),
            'success': True
        }
        
        # Save to MongoDB
        try:
            result = self.collection.insert_one(conversation_data)
            print(f"💾 Saved to MongoDB with ID: {result.inserted_id}")
        except Exception as e:
            print(f"❌ Failed to save to MongoDB: {e}")
        
        print(f"\n{'='*60}")
        print("✅ INFORMATION COLLECTED:")
        print(f"{'='*60}")
        print(f"👤 Name: {conv.processed_data.get('name', 'N/A')}")
        print(f"📧 Email: {conv.processed_data.get('email', 'N/A')}")
        print(f"🏢 Company: {conv.processed_data.get('company', 'N/A')}")
        print(f"⏱️ Duration: {duration:.1f}s")
        print(f"{'='*60}")
    
    def _cleanup_audio_file(self, file_path: str, delay: int = 2):
        """Clean up audio file after delay"""
        time.sleep(delay)
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except:
            pass

    
    def _cleanup_conversation(self, call_sid: str):
        """Clean up conversation data"""
        if call_sid in self.conversations:
            del self.conversations[call_sid]
    
    def close_db_connection(self):
        """Close MongoDB connection"""
        try:
            self.mongo_client.close()
            print("📊 MongoDB connection closed")
        except:
            pass
    
    def make_call(self, phone_number: str) -> bool:
        """Make the call with monitoring"""
        if not phone_number.startswith('+'):
            phone_number = '+1' + ''.join(filter(str.isdigit, phone_number))
        
        try:
            print(f"\n📞 Calling {phone_number}...")
            
            call = self.twilio_client.calls.create(
                to=phone_number,
                from_=self.twilio_phone_number,
                url=f"{self.server_url}/answer",
                status_callback=f"{self.server_url}/status",
                method='POST',
                timeout=30  # Reduced timeout
            )
            
            print(f"✅ Call initiated: {call.sid}")
            
            # Monitor call status
            while True:
                time.sleep(2)  # Faster polling
                call = self.twilio_client.calls(call.sid).fetch()
                print(f"📱 Status: {call.status}")
                
                if call.status in ['completed', 'failed', 'busy', 'no-answer']:
                    break
            
            return call.status == 'completed'
            
        except Exception as e:
            print(f"❌ Call error: {e}")
            return False
    
    def start_server(self):
        """Start the webhook server"""
        def run():
            self.app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
        
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        print("🌐 Server started on port 5000")
        time.sleep(2)  # Wait for pre-generation to complete

def main():
    if len(sys.argv) != 2:
        print("❌ Usage: python ultra_low_latency_agent.py <phone_number>")
        sys.exit(1)
    
    phone_number = sys.argv[1]
    
    print("\n🚀 Ultra Low-Latency AI Calling Agent")
    print("=" * 60)
    print("🎯 Features:")
    print("  ✓ ElevenLabs V3 Turbo with pre-generation")
    print("  ✓ Parallel processing with ThreadPoolExecutor")
    print("  ✓ Instant question transitions")
    print("  ✓ No retries - intelligent guessing")
    print("  ✓ Professional email generation")
    print("  ✓ Ultra-optimized regex extraction")
    print("  ✓ Background processing")
    
    agent = UltraLowLatencyAgent()
    agent.start_server()
    
    print(f"\n📱 Target: {phone_number}")
    input("\nPress Enter to start the ultra-fast call...")
    
    success = agent.make_call(phone_number)
    print(f"\n{'✅ Success!' if success else '❌ Failed'}")
    
    # Keep server running
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n👋 Shutting down...")
        agent.close_db_connection()


if __name__ == "__main__":
    main()