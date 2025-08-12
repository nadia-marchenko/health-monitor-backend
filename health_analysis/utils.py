import re
import os
import tempfile
from io import BytesIO
from typing import List, Dict, Tuple, Optional
import logging

import PyPDF2
from PIL import Image
import pytesseract
import cv2
import numpy as np
import magic
import google.generativeai as genai
from django.conf import settings

logger = logging.getLogger(__name__)


class DocumentParser:
    """Utility class for parsing health documents"""
    
    def __init__(self):
        self.common_analysis_patterns = {
            'vitamin_d': [
                r'vitamin\s*d\s*(?:25\s*oh|total)?',
                r'25\s*hydroxyvitamin\s*d',
                r'calcidiol',
                r'25\(oh\)d'
            ],
            'vitamin_b12': [
                r'vitamin\s*b\s*12',
                r'cobalamin',
                r'cyanocobalamin'
            ],
            'iron': [
                r'iron\s*(?:serum)?',
                r'fe\s*(?:serum)?',
                r'ferritin'
            ],
            'zinc': [
                r'zinc\s*(?:serum)?',
                r'zn\s*(?:serum)?'
            ],
            'magnesium': [
                r'magnesium\s*(?:serum)?',
                r'mg\s*(?:serum)?'
            ],
            'calcium': [
                r'calcium\s*(?:serum|total)?',
                r'ca\s*(?:serum|total)?'
            ]
        }
        
        self.unit_patterns = [
            r'ng/ml', r'μg/l', r'μg/dl', r'nmol/l', r'pmol/l',
            r'mg/dl', r'mg/l', r'mmol/l', r'μmol/l',
            r'iu/ml', r'iu/l', r'u/l', r'mu/l'
        ]

    def extract_text_from_pdf(self, file_path: str) -> str:
        """Extract text from PDF file"""
        try:
            text = ""
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                for page in pdf_reader.pages:
                    text += page.extract_text() + "\n"
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting text from PDF: {e}")
            return ""

    def preprocess_image(self, image_path: str) -> str:
        """Preprocess image for better OCR results"""
        try:
            # Read image
            img = cv2.imread(image_path)
            
            # Convert to grayscale
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            
            # Apply Gaussian blur to reduce noise
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            
            # Apply threshold to get black text on white background
            _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
            # Save preprocessed image temporarily
            temp_path = image_path.replace('.', '_processed.')
            cv2.imwrite(temp_path, thresh)
            
            return temp_path
        except Exception as e:
            logger.error(f"Error preprocessing image: {e}")
            return image_path

    def extract_text_from_image(self, file_path: str) -> str:
        """Extract text from image using OCR"""
        try:
            # Preprocess image for better OCR
            processed_path = self.preprocess_image(file_path)
            
            # Configure tesseract
            custom_config = r'--oem 3 --psm 6 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.,():/-μ '
            
            # Extract text
            text = pytesseract.image_to_string(processed_path, config=custom_config)
            
            # Clean up temporary file
            if processed_path != file_path and os.path.exists(processed_path):
                os.remove(processed_path)
            
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting text from image: {e}")
            return ""

    def parse_analysis_results(self, text: str) -> List[Dict]:
        """Parse health analysis results from text"""
        results = []
        lines = text.split('\n')
        
        for i, line in enumerate(lines):
            line = line.strip().lower()
            if not line:
                continue
                
            # Look for analysis patterns
            for analysis_name, patterns in self.common_analysis_patterns.items():
                for pattern in patterns:
                    if re.search(pattern, line, re.IGNORECASE):
                        # Found potential analysis, now look for values
                        value_info = self._extract_value_from_line(line)
                        if not value_info:
                            # Check next few lines for values
                            for j in range(1, min(4, len(lines) - i)):
                                next_line = lines[i + j].strip()
                                value_info = self._extract_value_from_line(next_line)
                                if value_info:
                                    break
                        
                        if value_info:
                            result = {
                                'analysis_name': self._clean_analysis_name(line),
                                'standard_name': analysis_name.replace('_', ' ').title(),
                                'value': value_info['value'],
                                'unit': value_info['unit'],
                                'reference_range': value_info.get('reference_range', ''),
                                'raw_text': line,
                                'confidence': 0.8  # Base confidence
                            }
                            results.append(result)
                        break
        
        return self._deduplicate_results(results)

    def _extract_value_from_line(self, line: str) -> Optional[Dict]:
        """Extract numerical values and units from a line"""
        # Pattern to match numbers with units
        value_pattern = r'(\d+(?:\.\d+)?)\s*([a-zA-Zμ/]+)'
        
        matches = re.findall(value_pattern, line)
        if not matches:
            return None
        
        for value_str, unit in matches:
            unit = unit.lower().strip()
            # Check if unit matches known medical units
            for unit_pattern in self.unit_patterns:
                if re.search(unit_pattern.lower(), unit):
                    try:
                        value = float(value_str)
                        # Look for reference range in the same line
                        ref_range = self._extract_reference_range(line)
                        return {
                            'value': value,
                            'unit': unit,
                            'reference_range': ref_range
                        }
                    except ValueError:
                        continue
        
        return None

    def _extract_reference_range(self, line: str) -> str:
        """Extract reference range from text"""
        # Common reference range patterns
        patterns = [
            r'(?:ref|reference|normal)?\s*(?:range)?:?\s*(\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?)',
            r'\((\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?)\)',
            r'(\d+(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?)\s*(?:ng/ml|μg/l|mg/dl|nmol/l)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                return match.group(1)
        
        return ""

    def _clean_analysis_name(self, text: str) -> str:
        """Clean and standardize analysis name"""
        # Remove special characters and extra spaces
        cleaned = re.sub(r'[^\w\s]', ' ', text)
        cleaned = ' '.join(cleaned.split())
        return cleaned.title()

    def _deduplicate_results(self, results: List[Dict]) -> List[Dict]:
        """Remove duplicate results based on analysis name and value"""
        seen = set()
        unique_results = []
        
        for result in results:
            key = (result['analysis_name'], result['value'], result['unit'])
            if key not in seen:
                seen.add(key)
                unique_results.append(result)
        
        return unique_results


class GeminiVerifier:
    """AI verification using Google Gemini"""
    
    def __init__(self):
        api_key = getattr(settings, 'GEMINI_API_KEY', None)
        if api_key:
            genai.configure(api_key=api_key)
            self.model = self._initialize_model()
        else:
            self.model = None
            logger.warning("Gemini API key not configured")
    
    def _initialize_model(self):
        """Initialize Gemini model with fallback options"""
        # Try different model versions in order of preference
        # Based on testing, gemini-1.5-flash works well and has better availability
        model_names = ['gemini-1.5-flash', 'gemini-1.5-pro', 'gemini-1.0-pro', 'gemini-pro']
        
        for model_name in model_names:
            try:
                logger.info(f"Attempting to initialize Gemini model: {model_name}")
                model = genai.GenerativeModel(model_name)
                # Test the model with a simple prompt
                response = model.generate_content("Hello")
                logger.info(f"Successfully initialized Gemini model: {model_name}")
                return model
            except Exception as e:
                logger.warning(f"Failed to initialize {model_name}: {e}")
                continue
        
        logger.error("All Gemini model initialization attempts failed")
        return None
    
    def check_api_status(self) -> Dict:
        """Check API key validity and available models"""
        api_key = getattr(settings, 'GEMINI_API_KEY', None)
        if not api_key:
            return {
                'status': 'error',
                'message': 'No API key configured',
                'available_models': []
            }
        
        try:
            genai.configure(api_key=api_key)
            # Try to list models (this might not be available in all API versions)
            try:
                models = genai.list_models()
                available_models = [model.name for model in models if 'gemini' in model.name.lower()]
                return {
                    'status': 'success',
                    'message': 'API key is valid',
                    'available_models': available_models
                }
            except Exception as e:
                # If list_models is not available, try a simple test
                test_model = genai.GenerativeModel('gemini-1.5-pro')
                test_response = test_model.generate_content("Test")
                return {
                    'status': 'success',
                    'message': 'API key is valid (model listing not available)',
                    'available_models': ['gemini-1.5-pro']  # Assume this works
                }
        except Exception as e:
            return {
                'status': 'error',
                'message': f'API key validation failed: {str(e)}',
                'available_models': []
            }

    def verify_analysis_result(self, analysis_data: Dict) -> Dict:
        """Verify analysis result using Gemini AI"""
        if not self.model:
            return {
                'verified': False,
                'confidence': 0.0,
                'suggested_name': analysis_data['analysis_name'],
                'suggested_unit': analysis_data['unit'],
                'notes': 'AI verification not available - API key not configured'
            }

        try:
            prompt = self._create_verification_prompt(analysis_data)
            response = self.model.generate_content(prompt)
            
            return self._parse_ai_response(response.text)
        except Exception as e:
            logger.error(f"Error in AI verification: {e}")
            error_msg = str(e)
            
            # Provide more specific error messages
            if "404" in error_msg and "models/gemini" in error_msg:
                error_msg = "Gemini model not found. Please check your API key and model availability."
            elif "403" in error_msg:
                error_msg = "Access denied. Please check your API key permissions."
            elif "429" in error_msg:
                error_msg = "Rate limit exceeded. Please try again later or upgrade your API plan."
            elif "quota" in error_msg.lower():
                error_msg = "API quota exceeded. Please check your billing and usage limits."
            
            return {
                'verified': False,
                'confidence': 0.0,
                'suggested_name': analysis_data['analysis_name'],
                'suggested_unit': analysis_data['unit'],
                'notes': f'AI verification failed: {error_msg}'
            }

    def _create_verification_prompt(self, analysis_data: Dict) -> str:
        """Create prompt for AI verification"""
        return f"""
        Please verify this health analysis result and provide corrections if needed:
        
        Analysis Name: {analysis_data['analysis_name']}
        Value: {analysis_data['value']}
        Unit: {analysis_data['unit']}
        Reference Range: {analysis_data.get('reference_range', 'Not provided')}
        Raw Text: {analysis_data.get('raw_text', '')}
        
        Please respond in this exact format:
        VERIFIED: [YES/NO]
        CONFIDENCE: [0.0-1.0]
        SUGGESTED_NAME: [correct medical name]
        SUGGESTED_UNIT: [correct unit]
        NOTES: [any additional notes or corrections]
        
        Focus on:
        1. Is the analysis name medically accurate?
        2. Is the unit correct for this type of analysis?
        3. Does the value make sense for this analysis?
        4. Any standardization needed?
        """

    def _parse_ai_response(self, response_text: str) -> Dict:
        """Parse AI response into structured data"""
        try:
            lines = response_text.strip().split('\n')
            result = {
                'verified': False,
                'confidence': 0.0,
                'suggested_name': '',
                'suggested_unit': '',
                'notes': ''
            }
            
            for line in lines:
                line = line.strip()
                if line.startswith('VERIFIED:'):
                    result['verified'] = 'YES' in line.upper()
                elif line.startswith('CONFIDENCE:'):
                    try:
                        conf_str = line.split(':', 1)[1].strip()
                        result['confidence'] = float(conf_str)
                    except (ValueError, IndexError):
                        result['confidence'] = 0.5
                elif line.startswith('SUGGESTED_NAME:'):
                    result['suggested_name'] = line.split(':', 1)[1].strip()
                elif line.startswith('SUGGESTED_UNIT:'):
                    result['suggested_unit'] = line.split(':', 1)[1].strip()
                elif line.startswith('NOTES:'):
                    result['notes'] = line.split(':', 1)[1].strip()
            
            return result
        except Exception as e:
            logger.error(f"Error parsing AI response: {e}")
            return {
                'verified': False,
                'confidence': 0.0,
                'suggested_name': '',
                'suggested_unit': '',
                'notes': f'Error parsing AI response: {str(e)}'
            }


def get_file_type(file_path: str) -> str:
    """Detect file type using python-magic"""
    try:
        mime_type = magic.from_file(file_path, mime=True)
        if mime_type == 'application/pdf':
            return 'pdf'
        elif mime_type.startswith('image/'):
            return 'image'
        else:
            return 'unknown'
    except Exception:
        # Fallback to extension-based detection
        ext = os.path.splitext(file_path)[1].lower()
        if ext == '.pdf':
            return 'pdf'
        elif ext in ['.jpg', '.jpeg', '.png', '.tiff', '.bmp']:
            return 'image'
        else:
            return 'unknown'
