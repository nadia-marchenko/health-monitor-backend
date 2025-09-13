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


class HealthDocumentClassifier:
    """Classifier to determine if a document is a health analysis document"""
    
    def __init__(self):
        # Multilingual keywords for health analysis documents
        self.analysis_keywords = {
            'polish': [
                'badanie', 'wynik', 'wartości referencyjne', 'jednostki', 
                'biochemia', 'hematologia', 'immunologia', 'analiza',
                'norma', 'zakres', 'laboratorium', 'oznaczenie'
            ],
            'english': [
                'test', 'result', 'reference range', 'reference values', 'units',
                'biochemistry', 'hematology', 'immunology', 'analysis',
                'normal', 'range', 'laboratory', 'lab', 'assay'
            ],
            'german': [
                'test', 'ergebnis', 'referenzwerte', 'referenzbereich', 'einheit',
                'biochemie', 'hämatologie', 'immunologie', 'analyse',
                'normal', 'bereich', 'labor', 'bestimmung'
            ],
            'french': [
                'test', 'résultat', 'valeurs de référence', 'unité',
                'biochimie', 'hématologie', 'immunologie', 'analyse',
                'normal', 'gamme', 'laboratoire', 'dosage'
            ]
        }
        
        # Common medical units (language-agnostic)
        self.medical_units = [
            r'mg/dl', r'mmol/l', r'umol/l', r'μmol/l', r'g/l', r'%',
            r'ml/min/1[.,]73\s*m2', r'IU/L', r'U/L', r'ng/ml', r'pg/ml',
            r'mmHg', r'mEq/L', r'pmol/L', r'nmol/L', r'μg/L', r'mg/L'
        ]
        
        # Reference range patterns (language-agnostic)
        self.reference_patterns = [
            r'\d+([.,]\d+)?\s*-\s*\d+([.,]\d+)?',  # 0.5-1.0 or 0,5-1,0
            r'<\s*\d+([.,]\d+)?',                   # < 60
            r'>\s*\d+([.,]\d+)?',                   # > 30
            r'\d+([.,]\d+)?\s*–\s*\d+([.,]\d+)?',  # with en-dash
            r'\d+([.,]\d+)?\s*—\s*\d+([.,]\d+)?'   # with em-dash
        ]
        
        # Negative indicators - keywords that suggest non-analysis documents
        self.negative_keywords = {
            'polish': [
                'faktura', 'rachunek', 'płatność', 'termin wizyty', 'recepta',
                'wizyta', 'umowa', 'zgoda', 'adres', 'telefon', 'nip', 'regon'
            ],
            'english': [
                'invoice', 'bill', 'payment', 'appointment', 'prescription',
                'visit', 'agreement', 'consent', 'address', 'phone', 'insurance'
            ],
            'german': [
                'rechnung', 'zahlung', 'termin', 'rezept', 'besuch',
                'vereinbarung', 'einverständnis', 'adresse', 'telefon'
            ],
            'french': [
                'facture', 'paiement', 'rendez-vous', 'ordonnance', 'visite',
                'accord', 'consentement', 'adresse', 'téléphone'
            ]
        }
        
        # Table structure patterns for lab results
        self.table_patterns = [
            # Pattern for table headers (case insensitive)
            r'(?i)(?:badanie|test|analysis)\s*[\|\s]\s*(?:wynik|result|value)\s*[\|\s]\s*(?:jednostki|units)\s*[\|\s]\s*(?:wartości\s*referencyjne|reference\s*(?:values|range))',
            # Pattern for data rows with test name + value + unit + range
            r'[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż\s]{3,}\s+\d+([.,]\d+)?\s+[a-zA-Zμ/]+\s+\d+([.,]\d+)?\s*[-–—]\s*\d+([.,]\d+)?'
        ]

    def classify_document(self, text: str) -> Dict:
        """
        Classify if a document is a health analysis document
        Returns classification result with confidence score
        """
        text_lower = text.lower()
        
        # Calculate scores for different indicators
        analysis_score = self._calculate_analysis_score(text_lower)
        table_score = self._calculate_table_score(text)
        unit_score = self._calculate_unit_score(text)
        reference_score = self._calculate_reference_score(text)
        negative_score = self._calculate_negative_score(text_lower)
        
        # Must-have indicators (strong signals)
        must_have_score = table_score + unit_score + reference_score
        
        # Calculate overall confidence
        total_positive = analysis_score + must_have_score
        confidence = min(1.0, max(0.0, (total_positive - negative_score) / 10.0))
        
        # Decision logic
        is_analysis_document = (
            must_have_score >= 2 and  # Must have strong table/unit/reference signals (lowered from 3)
            confidence >= 0.4 and     # Minimum confidence threshold (lowered from 0.6)
            negative_score < 3         # Not too many negative indicators
        )
        
        return {
            'is_analysis_document': is_analysis_document,
            'confidence': confidence,
            'scores': {
                'analysis_keywords': analysis_score,
                'table_structure': table_score,
                'medical_units': unit_score,
                'reference_ranges': reference_score,
                'negative_indicators': negative_score
            },
            'reasoning': self._generate_reasoning(
                is_analysis_document, confidence, 
                analysis_score, table_score, unit_score, reference_score, negative_score
            )
        }

    def _calculate_analysis_score(self, text: str) -> float:
        """Calculate score based on analysis-related keywords"""
        score = 0
        for language, keywords in self.analysis_keywords.items():
            for keyword in keywords:
                # Count occurrences but cap contribution per keyword
                count = len(re.findall(rf'\b{re.escape(keyword)}\b', text))
                score += min(count, 2) * 0.5  # Max 1 point per keyword
        return min(score, 5.0)  # Cap at 5 points

    def _calculate_table_score(self, text: str) -> float:
        """Calculate score based on table structure patterns"""
        score = 0
        
        # Check for table header patterns
        for pattern in self.table_patterns:
            if re.search(pattern, text, re.IGNORECASE | re.MULTILINE):
                score += 2.0
        
        # Count rows that look like lab results (test + value + unit + range)
        lines = text.split('\n')
        result_rows = 0
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # Check if line has pattern: text + number + unit + reference range
            if self._looks_like_result_row(line):
                result_rows += 1
        
        # Score based on number of result rows
        if result_rows >= 5:
            score += 3.0
        elif result_rows >= 3:
            score += 2.0
        elif result_rows >= 1:
            score += 1.0
            
        return min(score, 5.0)

    def _looks_like_result_row(self, line: str) -> bool:
        """Check if a line looks like a lab result row"""
        # Pattern: test name + numeric value + unit + reference range
        patterns = [
            r'[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż\s\(\)]{3,}\s+\d+([.,]\d+)?\s+[a-zA-Zμ/%]+.*\d+([.,]\d+)?\s*[-–—]\s*\d+([.,]\d+)?',
            r'[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż\s\(\)]{3,}.*\d+([.,]\d+)?\s+(?:mg/dl|mmol/l|μmol/l|umol/l|ng/ml|%|IU/L|g/dl|pg/ml)',
            r'[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż\s\(\)]{3,}.*<\s*\d+|>\s*\d+',
            r'[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż\s\(\)]{3,}\s+\d+([.,]\d+)?\s+[a-zA-Zμ/%]+\s+\d+([.,]\d+)?\s*[-–—]\s*\d+([.,]\d+)?'
        ]
        
        for pattern in patterns:
            if re.search(pattern, line, re.IGNORECASE):
                return True
        return False

    def _calculate_unit_score(self, text: str) -> float:
        """Calculate score based on medical units present"""
        score = 0
        for unit_pattern in self.medical_units:
            count = len(re.findall(unit_pattern, text, re.IGNORECASE))
            score += min(count, 3) * 0.5  # Max 1.5 points per unit type
        return min(score, 4.0)

    def _calculate_reference_score(self, text: str) -> float:
        """Calculate score based on reference range patterns"""
        score = 0
        for pattern in self.reference_patterns:
            count = len(re.findall(pattern, text))
            score += min(count, 5) * 0.3  # Max 1.5 points per pattern type
        return min(score, 3.0)

    def _calculate_negative_score(self, text: str) -> float:
        """Calculate penalty score based on negative indicators"""
        score = 0
        for language, keywords in self.negative_keywords.items():
            for keyword in keywords:
                count = len(re.findall(rf'\b{re.escape(keyword)}\b', text))
                score += count * 0.5
        return score

    def _generate_reasoning(self, is_analysis: bool, confidence: float,
                          analysis_score: float, table_score: float, 
                          unit_score: float, reference_score: float, 
                          negative_score: float) -> str:
        """Generate human-readable reasoning for the classification"""
        reasons = []
        
        if is_analysis:
            reasons.append(f"Classified as health analysis document (confidence: {confidence:.2f})")
            if table_score >= 2:
                reasons.append("Strong table structure detected")
            if unit_score >= 2:
                reasons.append("Multiple medical units found")
            if reference_score >= 1:
                reasons.append("Reference ranges detected")
            if analysis_score >= 2:
                reasons.append("Analysis-related keywords present")
        else:
            reasons.append(f"Not classified as health analysis document (confidence: {confidence:.2f})")
            if table_score < 1:
                reasons.append("No clear table structure found")
            if unit_score < 1:
                reasons.append("Insufficient medical units")
            if negative_score >= 2:
                reasons.append("Administrative/non-analysis content detected")
        
        return "; ".join(reasons)


class DocumentParser:
    """Utility class for parsing health documents"""
    
    def __init__(self):
        # Initialize document classifier
        self.classifier = HealthDocumentClassifier()
        # Debug flag (toggle via settings.HEALTH_PARSING_DEBUG = True)
        self.debug = bool(getattr(settings, 'HEALTH_PARSING_DEBUG', False))

    def _debug(self, message: str) -> None:
        """Emit debug logs if HEALTH_PARSING_DEBUG is enabled"""
        if self.debug:
            logger.info(f"[ParsingDebug] {message}")
        
        # Enhanced multilingual analysis patterns
        self.common_analysis_patterns = {
            'vitamin_d': [
                # English
                r'vitamin\s*d\s*(?:25\s*oh|total)?',
                r'25\s*hydroxyvitamin\s*d',
                r'calcidiol',
                r'25\(oh\)d',
                # Polish
                r'witamina\s*d',
                r'cholecalciferol',
                # German
                r'vitamin\s*d',
                r'cholecalciferol',
                # French
                r'vitamine\s*d'
            ],
            'vitamin_b12': [
                # English
                r'vitamin\s*b\s*12',
                r'cobalamin',
                r'cyanocobalamin',
                # Polish
                r'witamina\s*b\s*12',
                r'kobalamina',
                # German
                r'vitamin\s*b\s*12',
                r'cobalamin',
                # French
                r'vitamine\s*b\s*12',
                r'cobalamine'
            ],
            'iron': [
                # English
                r'iron\s*(?:serum)?',
                r'fe\s*(?:serum)?',
                r'ferritin',
                # Polish
                r'żelazo',
                r'ferytyna',
                # German
                r'eisen',
                r'ferritin',
                # French
                r'fer',
                r'ferritine'
            ],
            'glucose': [
                # English
                r'glucose\s*(?:serum|plasma)?',
                r'blood\s*sugar',
                # Polish
                r'glukoza',
                r'cukier\s*we\s*krwi',
                # German
                r'glukose',
                r'blutzucker',
                # French
                r'glucose',
                r'glycémie'
            ],
            'cholesterol': [
                # English
                r'cholesterol\s*(?:total)?',
                r'ldl\s*cholesterol',
                r'hdl\s*cholesterol',
                # Polish
                r'cholesterol',
                r'ldl',
                r'hdl',
                # German
                r'cholesterin',
                # French
                r'cholestérol'
            ],
            'hemoglobin': [
                # English
                r'hemoglobin',
                r'haemoglobin',
                r'hgb?',
                # Polish
                r'hemoglobina',
                r'hgb?',
                # German
                r'hämoglobin',
                r'hb',
                # French
                r'hémoglobine'
            ],
            'creatinine': [
                # English
                r'creatinine',
                r'creat',
                # Polish
                r'kreatynina',
                # German
                r'kreatinin',
                # French
                r'créatinine'
            ],
            'zinc': [
                # English
                r'zinc\s*(?:serum)?',
                r'zn\s*(?:serum)?',
                # Polish
                r'cynk',
                # German
                r'zink',
                # French
                r'zinc'
            ],
            'magnesium': [
                # English
                r'magnesium\s*(?:serum)?',
                r'mg\s*(?:serum)?',
                # Polish
                r'magnez',
                # German
                r'magnesium',
                # French
                r'magnésium'
            ],
            'calcium': [
                # English
                r'calcium\s*(?:serum|total)?',
                r'ca\s*(?:serum|total)?',
                # Polish
                r'wapń',
                # German
                r'kalzium',
                r'calcium',
                # French
                r'calcium'
            ],
            'thyroid_tsh': [
                # English
                r'tsh',
                r'thyroid\s*stimulating\s*hormone',
                # Polish
                r'tsh',
                r'hormon\s*tyreotropowy',
                # German
                r'tsh',
                r'thyreotropin',
                # French
                r'tsh',
                r'thyréostimuline'
            ],
            'urea': [
                # English
                r'urea',
                r'blood\s*urea\s*nitrogen',
                r'bun',
                # Polish
                r'mocznik',
                # German
                r'harnstoff',
                # French
                r'urée'
            ]
        }
        
        # Enhanced unit patterns with more variations
        self.unit_patterns = [
            r'ng/ml', r'μg/l', r'μg/dl', r'nmol/l', r'pmol/l',
            r'mg/dl', r'mg/l', r'mmol/l', r'μmol/l', r'umol/l',
            r'iu/ml', r'iu/l', r'u/l', r'mu/l', r'miu/ml',
            r'g/l', r'g/dl', r'%', r'pg/ml', r'mmhg',
            r'ml/min/1[.,]73\s*m2', r'ml/min'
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
        """Parse health analysis results from text with document classification"""
        # First, classify if this is a health analysis document
        classification = self.classifier.classify_document(text)
        self._debug(f"Classification: {classification}")
        self._debug(f"Text length: {len(text)} | Lines: {len(text.split('\n'))}")
        
        if not classification['is_analysis_document']:
            # Document is not a health analysis - return empty results with classification info
            logger.info(f"Document rejected: {classification['reasoning']}")
            return []
        
        logger.info(f"Document accepted for analysis: {classification['reasoning']}")
        
        results = []
        lines = text.split('\n')
        
        # Try new Polish Medicover parsing first
        medicover_results = self._parse_medicover_format(lines)
        if medicover_results:
            self._debug(f"Found {len(medicover_results)} results using Medicover parsing")
            results.extend(medicover_results)
            # If Medicover parsing found results, skip other parsing methods to avoid duplicates
            self._debug(f"Total parsed results before de-dup: {len(results)}")
            return self._deduplicate_results(results)
        
        # Enhanced parsing with better table detection
        table_rows = self._detect_table_rows(lines)
        self._debug(f"Detected table-like rows: {len(table_rows)}")
        if table_rows[:3]:
            for i, tr in enumerate(table_rows[:3]):
                self._debug(f"Sample row {i}: {tr['line']}")
        
        # Process detected table rows first (higher confidence)
        for row_info in table_rows:
            result = self._parse_table_row(row_info)
            if result:
                result['confidence'] = 0.9  # High confidence for table data
                results.append(result)
            else:
                self._debug(f"Failed to parse table row at line {row_info['line_index']}: {row_info['line']}")
        
        # Then look for analysis patterns in remaining text (lower confidence)
        for i, line in enumerate(lines):
            line = line.strip()
            if not line or self._is_table_row(line):
                continue  # Skip empty lines and already processed table rows
            
            # Look for analysis patterns with improved matching
            for analysis_name, patterns in self.common_analysis_patterns.items():
                for pattern in patterns:
                    if re.search(pattern, line, re.IGNORECASE):
                        self._debug(f"Pattern hit '{analysis_name}' at line {i}: {line}")
                        # Found potential analysis, now look for values
                        value_info = self._extract_value_from_line_improved(line, lines, i)
                        if not value_info:
                            # Check next few lines for values
                            for j in range(1, min(4, len(lines) - i)):
                                next_line = lines[i + j].strip()
                                value_info = self._extract_value_from_line_improved(next_line, lines, i + j)
                                if value_info:
                                    break
                        
                        if value_info:
                            # Extract clean analysis name
                            clean_name = self._extract_clean_analysis_name(line, analysis_name)
                            
                            result = {
                                'analysis_name': clean_name,
                                'standard_name': analysis_name.replace('_', ' ').title(),
                                'value': value_info['value'],
                                'unit': value_info['unit'],
                                'reference_range': value_info.get('reference_range', ''),
                                'raw_text': line,
                                'confidence': 0.7,  # Medium confidence for pattern matching
                                'classification_info': classification
                            }
                            results.append(result)
                            self._debug(f"Added result from pattern at line {i}: {result}")
                        break
        
        self._debug(f"Total parsed results before de-dup: {len(results)}")
        return self._deduplicate_results(results)

    def _detect_table_rows(self, lines: List[str]) -> List[Dict]:
        """Detect table rows that contain lab results"""
        table_rows = []
        
        for i, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue
                
            # Check if this line looks like a table row with lab results
            if self._is_table_row(line):
                self._debug(f"Line {i} looks like table row: {line}")
                table_rows.append({
                    'line': line,
                    'line_index': i,
                    'all_lines': lines
                })
        
        return table_rows

    def _parse_table_row(self, row_info: Dict) -> Optional[Dict]:
        """Parse a detected table row to extract analysis information"""
        line = row_info['line']
        line_index = row_info['line_index']
        all_lines = row_info['all_lines']
        self._debug(f"Parsing table row (line {line_index}): {line}")
        
        # Enhanced patterns for table row parsing with flexible spacing
        # Pattern 1: Test name (including numbers) | Value | Unit | Reference range
        pattern1 = r'([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\)-]+?)\s{2,}(\d+(?:[.,]\d+)?)\s+([a-zA-Zμ/%]+(?:/[a-zA-Z]+)?)\s+(\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?)'
        
        # Pattern 2: Test name (including numbers) with value and unit, then reference range
        pattern2 = r'([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\)-]+?)\s{2,}(\d+(?:[.,]\d+)?)\s+([a-zA-Zμ/%]+(?:/[a-zA-Z]+)?)\s+(\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?|<\s*\d+(?:[.,]\d+)?|>\s*\d+(?:[.,]\d+)?)'
        
        # Pattern 3: Test name (including numbers) with value and unit, then anything
        pattern3 = r'([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\)-]+?)\s{2,}(\d+(?:[.,]\d+)?)\s+([a-zA-Zμ/%]+(?:/[a-zA-Z]+)?)\s+(.*?)$'
        
        # Pattern 4: Simple test name (including numbers) and value with unit only
        pattern4 = r'([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\)-]+?)\s{2,}(\d+(?:[.,]\d+)?)\s+([a-zA-Zμ/%]+(?:/[a-zA-Z]+)?)'
        
        # Pattern 5: Medicover format - Reference range BEFORE test name: [ref_range][test_name] [value] [unit]
        pattern5 = r'(\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?)([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\).-]+?)\s+(\d+(?:[.,]\d+)?)\s+([a-zA-Zμ/%]+(?:/[a-zA-Z]+)?)'
        
        # Pattern 6: Medicover format with inequality - [<|>][value][test_name] [value] [unit]
        pattern6 = r'([<>]\s*\d+(?:[.,]\d+)?)([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\).-]+?)\s+(\d+(?:[.,]\d+)?)\s+([a-zA-Zμ/%]+(?:/[a-zA-Z]+)?)'
        
        # Pattern 7: GFR and similar patterns - [test_name] [value] [complex_unit]
        pattern7 = r'([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s]+?)\s+(\d+(?:[.,]\d+)?)\s+(ml/min/1[.,]73\s*m2)'
        
        # Try standard patterns first (patterns 1-4, 7)
        for pattern in [pattern1, pattern2, pattern3, pattern4, pattern7]:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                self._debug("Matched standard pattern for table row")
                groups = match.groups()
                test_name = groups[0].strip()
                value_str = groups[1].replace(',', '.')  # Normalize decimal separator
                unit = groups[2].strip()
                
                # Get reference range
                reference_range = ""
                if len(groups) >= 4 and groups[3]:
                    potential_ref = groups[3].strip()
                    # Check if the 4th group looks like a reference range
                    if re.search(r'\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?|<\s*\d+|>\s*\d+', potential_ref):
                        reference_range = potential_ref
                    else:
                        # Extract reference range from the potential_ref text
                        ref_match = re.search(r'(\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?|<\s*\d+(?:[.,]\d+)?|>\s*\d+(?:[.,]\d+)?)', potential_ref)
                        if ref_match:
                            reference_range = ref_match.group(1)
                
                if not reference_range:
                    # Look for reference range in nearby lines
                    reference_range = self._extract_reference_range_improved(line, all_lines, line_index)
                
                try:
                    value = float(value_str)
                    
                    # Validate that this looks like a medical test
                    if self._is_valid_medical_value(value, unit) and len(test_name) >= 3:
                        # Clean up test name
                        clean_name = re.sub(r'[^\w\s\(\)]', ' ', test_name)
                        clean_name = ' '.join(clean_name.split()).title()
                        
                        return {
                            'analysis_name': clean_name,
                            'standard_name': self._standardize_test_name(clean_name),
                            'value': value,
                            'unit': unit.lower(),
                            'reference_range': self._normalize_reference_range(reference_range),
                            'raw_text': line
                        }
                    else:
                        self._debug(f"Rejected by validation | test_name='{test_name}' value='{value_str}' unit='{unit}' ref='{reference_range}'")
                except ValueError:
                    self._debug(f"Value conversion error for '{value_str}' in line: {line}")
                    continue
        
        # Try Medicover patterns (patterns 5-6) where reference range comes first
        for pattern_name, pattern in [('pattern5', pattern5), ('pattern6', pattern6)]:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                self._debug(f"Matched {pattern_name} for table row")
                groups = match.groups()
                reference_range = groups[0].strip()  # Reference range is first
                test_name = groups[1].strip()        # Test name is second
                value_str = groups[2].replace(',', '.')  # Value is third
                unit = groups[3].strip()             # Unit is fourth
                
                try:
                    value = float(value_str)
                    
                    # Validate that this looks like a medical test
                    if self._is_valid_medical_value(value, unit) and len(test_name) >= 3:
                        # Clean up test name
                        clean_name = re.sub(r'[^\w\s\(\)]', ' ', test_name)
                        clean_name = ' '.join(clean_name.split()).title()
                        
                        return {
                            'analysis_name': clean_name,
                            'standard_name': self._standardize_test_name(clean_name),
                            'value': value,
                            'unit': unit.lower(),
                            'reference_range': self._normalize_reference_range(reference_range),
                            'raw_text': line
                        }
                    else:
                        self._debug(f"Rejected Medicover row by validation | test_name='{test_name}' value='{value_str}' unit='{unit}' ref='{reference_range}'")
                except ValueError:
                    self._debug(f"Value conversion error for '{value_str}' in Medicover row: {line}")
                    continue
        
        self._debug("No parsing pattern matched this row")
        return None

    def _is_table_row(self, line: str) -> bool:
        """Check if a line is likely a table row with lab results"""
        # Check standard patterns
        if self.classifier._looks_like_result_row(line):
            return True
        
        # Check Medicover patterns specifically
        medicover_patterns = [
            # Reference range followed by test name and value
            r'\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\).-]+?\s+\d+(?:[.,]\d+)?\s+[a-zA-Zμ/%]+',
            # Inequality followed by test name and value
            r'[<>]\s*\d+(?:[.,]\d+)?[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\).-]+?\s+\d+(?:[.,]\d+)?\s+[a-zA-Zμ/%]+',
            # Test name followed by value and complex unit (like GFR)
            r'[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s]+?\s+\d+(?:[.,]\d+)?\s+ml/min/1[.,]73\s*m2'
        ]
        
        for pattern in medicover_patterns:
            if re.search(pattern, line, re.IGNORECASE):
                return True
        
        return False

    def _standardize_test_name(self, name: str) -> str:
        """Standardize test name to match common analysis patterns"""
        name_lower = name.lower()
        
        # Map to standard names
        mappings = {
            'vitamin d': 'Vitamin D',
            'witamina d': 'Vitamin D',
            'vitamine d': 'Vitamin D',
            'vitamin b12': 'Vitamin B12',
            'witamina b12': 'Vitamin B12',
            'vitamine b12': 'Vitamin B12',
            'iron': 'Iron',
            'żelazo': 'Iron',
            'eisen': 'Iron',
            'fer': 'Iron',
            'glucose': 'Glucose',
            'glukoza': 'Glucose',
            'glukose': 'Glucose',
            'cholesterol': 'Cholesterol',
            'cholesterin': 'Cholesterol',
            'cholestérol': 'Cholesterol',
            'hemoglobin': 'Hemoglobin',
            'hemoglobina': 'Hemoglobin',
            'hämoglobin': 'Hemoglobin',
            'hémoglobine': 'Hemoglobin',
            'creatinine': 'Creatinine',
            'kreatynina': 'Creatinine',
            'kreatinin': 'Creatinine',
            'créatinine': 'Creatinine',
            'gfr': 'GFR',
            'gfr wg mdrd': 'GFR (MDRD)',
            'gfr mdrd': 'GFR (MDRD)'
        }
        
        for key, standard in mappings.items():
            if key in name_lower:
                return standard
        
        return name  # Return original if no mapping found

    def _extract_value_from_line_improved(self, line: str, all_lines: List[str], line_index: int) -> Optional[Dict]:
        """Extract numerical values and units from a line with improved parsing"""
        # Improved patterns for medical values
        # Handle decimal numbers better (e.g., 0.69, 1.25, etc.)
        value_patterns = [
            r'(\d+\.\d+)\s*([a-zA-Zμ/]+)',  # Decimal numbers (e.g., 0.69 ng/ml)
            r'(\d+)\s*([a-zA-Zμ/]+)',       # Whole numbers (e.g., 25 ng/ml)
            r'(\d+\.\d+)\s*([a-zA-Zμ/]+)',  # Another decimal pattern
        ]
        
        for pattern in value_patterns:
            matches = re.findall(pattern, line, re.IGNORECASE)
            if matches:
                for value_str, unit in matches:
                    unit = unit.lower().strip()
                    
                    # Check if unit matches known medical units
                    for unit_pattern in self.unit_patterns:
                        if re.search(unit_pattern.lower(), unit):
                            try:
                                value = float(value_str)
                                
                                # Validate the value makes sense for medical tests
                                if self._is_valid_medical_value(value, unit):
                                    # Look for reference range in the same line or nearby lines
                                    ref_range = self._extract_reference_range_improved(line, all_lines, line_index)
                                    return {
                                        'value': value,
                                        'unit': unit,
                                        'reference_range': ref_range
                                    }
                            except ValueError:
                                continue
        
        return None

    def _is_valid_medical_value(self, value: float, unit: str) -> bool:
        """Check if the value makes sense for medical tests"""
        # Define reasonable ranges for different units
        unit_ranges = {
            'ng/ml': (0.1, 1000),
            'μg/l': (0.1, 1000),
            'μg/dl': (0.1, 1000),
            'umol/l': (0.1, 1000),
            'nmol/l': (1, 10000),
            'pmol/l': (1, 100000),
            'mg/dl': (0.1, 1000),
            'mg/l': (0.1, 1000),
            'mmol/l': (0.01, 100),
            'μmol/l': (0.1, 1000),
            'iu/ml': (0.1, 10000),
            'iu/l': (0.1, 100000),
            'u/l': (0.1, 10000),
            'mu/l': (0.1, 100000),
            'g/dl': (0.1, 50),
            'pg/ml': (1, 10000),
            'ml/min/1,73 m2': (5, 200),
            'ml/min/1.73 m2': (5, 200),
        }
        
        for unit_pattern, (min_val, max_val) in unit_ranges.items():
            if re.search(unit_pattern, unit):
                return min_val <= value <= max_val
        
        # If unit not recognized, accept reasonable range
        return 0.01 <= value <= 10000

    def _extract_reference_range_improved(self, line: str, all_lines: List[str], line_index: int) -> str:
        """Extract reference range from text with improved multilingual patterns"""
        # Enhanced multilingual reference range patterns
        patterns = [
            # Standard range patterns (language-agnostic)
            r'(\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?)',  # 0.5-1.0 or 0,5-1,0
            r'<\s*(\d+(?:[.,]\d+)?)',                         # < 60
            r'>\s*(\d+(?:[.,]\d+)?)',                         # > 30
            r'(\d+(?:[.,]\d+)?\s*±\s*\d+(?:[.,]\d+)?)',      # 50 ± 10
            
            # With reference keywords (multilingual)
            r'(?:ref|reference|referenz|référence|wartości?\s*referencyjne?|norma|normal|zakres)[\s:]*(\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?)',
            r'\((\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?)\)',
            
            # With units
            r'(\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?)\s*(?:ng/ml|μg/l|μg/dl|mg/dl|mg/l|mmol/l|μmol/l|umol/l|g/l|%|iu/ml|iu/l|u/l|pmol/l|nmol/l)',
            
            # Complex patterns with descriptive text
            r'(?:wartość|value|wert|valeur)?\s*(?:normalna|normal|normale)?\s*(?:zakres|range|bereich|gamme)?[\s:]*(\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?)',
            
            # Patterns with inequality signs and context
            r'(?:wartość|value|wert|valeur)?\s*(?:poniżej|below|unter|en dessous de)?\s*<\s*(\d+(?:[.,]\d+)?)',
            r'(?:wartość|value|wert|valeur)?\s*(?:powyżej|above|über|au-dessus de)?\s*>\s*(\d+(?:[.,]\d+)?)',
            
            # Patterns for special ranges
            r'(\d+(?:[.,]\d+)?)\s*(?:lub|or|oder|ou)\s*(?:więcej|more|mehr|plus)',  # 60 or more
            r'(?:do|up to|bis zu|jusqu\'à)\s*(\d+(?:[.,]\d+)?)',                   # up to 100
        ]
        
        # Check current line first
        for pattern in patterns:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                return self._normalize_reference_range(match.group(1))
        
        # Check nearby lines (within 2 lines before and after)
        for i in range(max(0, line_index - 2), min(len(all_lines), line_index + 3)):
            if i == line_index:
                continue
            nearby_line = all_lines[i].strip()
            if not nearby_line:
                continue
                
            for pattern in patterns:
                match = re.search(pattern, nearby_line, re.IGNORECASE)
                if match:
                    return self._normalize_reference_range(match.group(1))
        
        # Special case: look for common reference value indicators
        reference_indicators = [
            r'(?:norma|normal|ref|reference)[\s:]*(\d+(?:[.,]\d+)?)',
            r'(\d+(?:[.,]\d+)?)\s*(?:jest|is|ist|est)\s*(?:normą|normal|normale)',
        ]
        
        for pattern in reference_indicators:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                return self._normalize_reference_range(match.group(1))
        
        return ""

    def _normalize_reference_range(self, range_str: str) -> str:
        """Normalize reference range format"""
        if not range_str:
            return ""
        
        # Replace comma with dot for decimal numbers
        normalized = range_str.replace(',', '.')
        
        # Normalize different dash types to standard hyphen
        normalized = re.sub(r'[–—]', '-', normalized)
        
        # Clean up extra spaces
        normalized = re.sub(r'\s+', ' ', normalized).strip()
        
        return normalized

    def _extract_clean_analysis_name(self, line: str, standard_name: str) -> str:
        """Extract clean analysis name from line, avoiding person names"""
        # Remove common person name patterns
        line_clean = re.sub(r'\b(?:mr|mrs|ms|dr|prof)\s+\w+', '', line, flags=re.IGNORECASE)
        line_clean = re.sub(r'\b\w+\s+\w+\s+(?:street|avenue|road|drive|lane)', '', line_clean, flags=re.IGNORECASE)
        
        # Look for analysis-specific keywords
        analysis_keywords = {
            'vitamin_d': ['vitamin d', '25-hydroxy', 'calcidiol', '25(oh)d'],
            'vitamin_b12': ['vitamin b12', 'cobalamin', 'cyanocobalamin'],
            'iron': ['iron', 'fe', 'ferritin'],
            'zinc': ['zinc', 'zn'],
            'magnesium': ['magnesium', 'mg'],
            'calcium': ['calcium', 'ca'],
        }
        
        keywords = analysis_keywords.get(standard_name, [])
        for keyword in keywords:
            if re.search(keyword, line_clean, re.IGNORECASE):
                # Extract the part of the line containing the keyword
                match = re.search(f'([^.]*{keyword}[^.]*)', line_clean, re.IGNORECASE)
                if match:
                    clean_name = match.group(1).strip()
                    # Clean up the name
                    clean_name = re.sub(r'[^\w\s]', ' ', clean_name)
                    clean_name = ' '.join(clean_name.split())
                    return clean_name.title()
        
        # Fallback: use standard name
        return standard_name.replace('_', ' ').title()

    def _extract_value_from_line(self, line: str) -> Optional[Dict]:
        """Extract numerical values and units from a line (legacy method)"""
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
        """Extract reference range from text (legacy method)"""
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

    def _parse_medicover_format(self, lines: List[str]) -> List[Dict]:
        """Parse Polish Medicover format specifically"""
        results = []
        processed_lines = set()  # Track processed lines to avoid duplicates
        i = 0
        
        while i < len(lines):
            line = lines[i].strip()
            if not line or i in processed_lines:
                i += 1
                continue
            
            # Pattern 1: Reference range followed by test name, value, and unit
            # Example: "0,50 - 1,00Kreatynina (jedn. tradyc.) 0,83 mg/dl"
            pattern1 = r'^(\d+(?:[.,]\d+)?\s*[-–—]\s*\d+(?:[.,]\d+)?)([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\).-]+?)\s+(\d+(?:[.,]\d+)?)\s+([a-zA-Zμ/%]+(?:/[a-zA-Z0-9,.]+)?(?:\s*m2)?)'
            
            # Pattern 2: Inequality reference followed by test name, value, and unit
            # Example: "< 60 wartość GFR wskazuje na"
            pattern2 = r'^([<>]\s*\d+(?:[.,]\d+)?)([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9\s\(\).-]+?)\s+(\d+(?:[.,]\d+)?)\s+([a-zA-Zμ/%]+(?:/[a-zA-Z0-9,.]+)?(?:\s*m2)?)'
            
            match = re.search(pattern1, line)
            if not match:
                match = re.search(pattern2, line)
            
            if match:
                reference_range = match.group(1).strip()
                test_name = match.group(2).strip()
                value_str = match.group(3).replace(',', '.')
                unit = match.group(4).strip()
                
                try:
                    value = float(value_str)
                    
                    # Clean up test name
                    clean_name = re.sub(r'^\s*[-–—]\s*', '', test_name)  # Remove leading dashes
                    clean_name = clean_name.strip()
                    
                    if clean_name and len(clean_name) >= 3:
                        result = {
                            'analysis_name': clean_name,
                            'value': value,
                            'unit': unit,
                            'reference_range': reference_range,
                            'raw_text': clean_name,
                            'ai_verification': {},
                            'editable': True
                        }
                        results.append(result)
                        processed_lines.add(i)
                        self._debug(f"Parsed Medicover result: {result}")
                except ValueError:
                    self._debug(f"Failed to convert value '{value_str}' in line: {line}")
            
            # Special handling for GFR with multi-line reference range
            elif 'GFR' in line.upper() and re.search(r'\d+', line):
                gfr_result, processed_gfr_lines = self._parse_gfr_section_improved(lines, i)
                if gfr_result:
                    results.append(gfr_result)
                    processed_lines.update(processed_gfr_lines)  # Mark GFR lines as processed
                    self._debug(f"Parsed GFR result: {gfr_result}")
            
            i += 1
        
        return results
    
    def _parse_gfr_section(self, lines: List[str], start_index: int) -> Optional[Dict]:
        """Parse GFR section with complex multi-line reference range"""
        # Look for GFR value and unit in nearby lines
        for i in range(start_index, min(len(lines), start_index + 10)):
            line = lines[i].strip()
            
            # Pattern for GFR: "GFR wg MDRD 86 ml/min/1,73 m2"
            gfr_pattern = r'(GFR[^0-9]*?)\s+(\d+(?:[.,]\d+)?)\s+(ml/min/1[.,]73\s*m2)'
            match = re.search(gfr_pattern, line, re.IGNORECASE)
            
            if match:
                test_name = match.group(1).strip()
                value_str = match.group(2).replace(',', '.')
                unit = match.group(3).strip()
                
                # Collect multi-line reference range
                ref_range_lines = []
                for j in range(max(0, start_index - 3), min(len(lines), start_index + 8)):
                    ref_line = lines[j].strip()
                    if any(keyword in ref_line.lower() for keyword in ['rekomendowana', 'wartość', 'chorobę', 'nerek', 'dowód']):
                        ref_range_lines.append(ref_line)
                
                reference_range = '\n'.join(ref_range_lines) if ref_range_lines else ""
                
                try:
                    value = float(value_str)
                    return {
                        'analysis_name': test_name,
                        'value': value,
                        'unit': unit,
                        'reference_range': reference_range,
                        'raw_text': test_name,
                        'ai_verification': {},
                        'editable': True
                    }
                except ValueError:
                    pass
        
        return None
    
    def _parse_gfr_section_improved(self, lines: List[str], start_index: int) -> Tuple[Optional[Dict], set]:
        """Parse GFR section with complex multi-line reference range, return result and processed line indices"""
        processed_lines = set()
        
        # Look for GFR value and unit in the current line first
        line = lines[start_index].strip()
        
        # Pattern for GFR: "GFR wg MDRD 86 ml/min/1,73 m2"
        gfr_pattern = r'(GFR[^0-9]*?)\s+(\d+(?:[.,]\d+)?)\s+(ml/min/1[.,]73\s*m2)'
        match = re.search(gfr_pattern, line, re.IGNORECASE)
        
        if match:
            test_name = match.group(1).strip()
            value_str = match.group(2).replace(',', '.')
            unit = match.group(3).strip()
            
            # Collect multi-line reference range
            ref_range_lines = []
            for j in range(max(0, start_index - 5), min(len(lines), start_index + 8)):
                ref_line = lines[j].strip()
                if any(keyword in ref_line.lower() for keyword in ['rekomendowana', 'wartość', 'chorobę', 'nerek', 'dowód']):
                    ref_range_lines.append(ref_line)
                    processed_lines.add(j)  # Mark reference lines as processed
            
            reference_range = '\n'.join(ref_range_lines) if ref_range_lines else ""
            processed_lines.add(start_index)  # Mark the GFR line as processed
            
            try:
                value = float(value_str)
                result = {
                    'analysis_name': test_name,
                    'value': value,
                    'unit': unit,
                    'reference_range': reference_range,
                    'raw_text': test_name,
                    'ai_verification': {},
                    'editable': True
                }
                return result, processed_lines
            except ValueError:
                pass
        
        return None, set()

    def format_parse_response(self, parsed_results: List[Dict], document_info: Dict = None) -> Dict:
        """Format parsing results into the expected response structure"""
        # Format each result to match expected structure
        formatted_results = []
        for result in parsed_results:
            formatted_result = {
                'analysis_name': result.get('analysis_name', ''),
                'value': result.get('value', 0),
                'unit': result.get('unit', ''),
                'reference_range': result.get('reference_range', ''),
                'raw_text': result.get('raw_text', ''),
                'ai_verification': result.get('ai_verification', {}),
                'editable': result.get('editable', True)
            }
            formatted_results.append(formatted_result)
        
        # Create the response structure
        response = {
            "message": "Document uploaded and parsed successfully. Please verify the data before saving.",
            "document_id": document_info.get('id') if document_info else None,
            "document": document_info or {},
            "parsed_results": formatted_results,
            "total_results": len(formatted_results),
            "next_step": "Verify the parsed data and use /save-analysis/ endpoint to save to database"
        }
        
        return response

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
