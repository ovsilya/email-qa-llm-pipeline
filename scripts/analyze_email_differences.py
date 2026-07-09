#!/usr/bin/env python3
"""
Analyze differences between good and problematic emails to understand why LLM fails.
"""

import re
import email
from pathlib import Path
from email.policy import default

def extract_html_from_eml(eml_path):
    """Extract HTML content from .eml file."""
    with open(eml_path, 'rb') as f:
        msg = email.message_from_bytes(f.read(), policy=default)
    
    html_content = None
    for part in msg.walk():
        if part.get_content_maintype() == 'text' and part.get_content_subtype() == 'html':
            charset = part.get_content_charset() or 'utf-8'
            try:
                html_content = part.get_payload(decode=True).decode(charset, errors='ignore')
                break
            except:
                pass
    
    return html_content, msg

def check_content_codes(html_content):
    """Check for content codes that regex looks for."""
    if not html_content:
        return {}
    
    html_lower = html_content.lower()
    
    codes = {
        'header': bool(re.search(r'cov\.wel\.t00\.f1\.[a-z0-9]', html_lower)),
        'hero': bool(re.search(r'cov\.wel\.t0[0-9]\.g1\.[a-z0-9]', html_lower)),
        'body': bool(re.search(r'cov\.wel\.t0[0-9]\.(h1|i1|j1|k1)\.[a-z0-9]', html_lower)),
        'view_online': bool(re.search(r'cov\.wel\.t0[0-9]\.a1\.[a-z0-9]', html_lower)),
        'footer': bool(re.search(r'cov\.wel\.t00\.(w1|x1|y1)\.[a-z0-9]', html_lower)),
    }
    
    return codes

def analyze_email_structure(eml_path):
    """Analyze email structure and content."""
    html_content, msg = extract_html_from_eml(eml_path)
    
    analysis = {
        'file_name': Path(eml_path).name,
        'subject': msg.get('subject', ''),
        'from': msg.get('from', ''),
        'html_size': len(html_content) if html_content else 0,
        'has_html': html_content is not None,
    }
    
    if html_content:
        # Check HTML structure
        analysis['html_doctype'] = 'HTML PUBLIC' if '<!DOCTYPE HTML PUBLIC' in html_content else 'html' if '<!DOCTYPE html' in html_content else 'none'
        analysis['html_tag_case'] = 'UPPERCASE' if '<HTML' in html_content or '<BODY' in html_content else 'lowercase'
        
        # Parse with regex (no BeautifulSoup dependency)
        try:
            # Count links
            analysis['num_links'] = len(re.findall(r'<a[^>]*href\s*=\s*["\']([^"\']*)["\']', html_content, re.I))
            analysis['num_images'] = len(re.findall(r'<img[^>]*>', html_content, re.I))
            
            # Extract text content (remove HTML tags)
            body_text = re.sub(r'<[^>]+>', ' ', html_content)
            body_text = re.sub(r'\s+', ' ', body_text)
            analysis['body_text_length'] = len(body_text)
            analysis['has_offer_keywords'] = bool(re.search(r'(discount|promo|save \$|per month|offer)', body_text, re.I))
            analysis['has_phone'] = bool(re.search(r'1?[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', body_text))
            analysis['has_unsub'] = bool(re.search(r'unsubscribe', body_text, re.I))
            
            # Check for footer content
            footer_text = body_text[-1000:] if len(body_text) > 1000 else body_text
            analysis['has_footer_content'] = bool(re.search(r'(exampleco|address|phone|www\.|\.ca|\.com)', footer_text, re.I))
            
        except Exception as e:
            analysis['parse_error'] = str(e)
        
        # Check content codes
        codes = check_content_codes(html_content)
        analysis.update(codes)
        
        # Check for specific patterns
        analysis['has_hero_section'] = bool(re.search(r'hero|banner|main.*image', html_content, re.I))
        analysis['has_body_section'] = bool(re.search(r'<body|<main|<content', html_content, re.I))
        
        # Check for view online link
        view_online_pattern = r'<a[^>]*>.*?(?:view.*?online|online.*?view).*?</a>'
        analysis['has_view_online_link'] = bool(re.search(view_online_pattern, html_content, re.I | re.DOTALL))
    
    return analysis

def main():
    good_emails = [
        'problematic_emails/Email_1.eml',
        'problematic_emails/Email_10.eml',
        'problematic_emails/Email_100.eml',
    ]
    
    problematic_emails = [
        'problematic_emails/Email_24439.eml',
        'problematic_emails/Email_25333.eml',
        'problematic_emails/Email_25478.eml',
    ]
    
    print("="*80)
    print("ANALYZING GOOD EMAILS (High Performance Batch)")
    print("="*80)
    
    good_analyses = []
    for eml_path in good_emails:
        if Path(eml_path).exists():
            analysis = analyze_email_structure(eml_path)
            good_analyses.append(analysis)
            print(f"\n{analysis['file_name']}:")
            print(f"  HTML size: {analysis['html_size']:,} chars")
            print(f"  DOCTYPE: {analysis.get('html_doctype', 'N/A')}")
            print(f"  HTML tag case: {analysis.get('html_tag_case', 'N/A')}")
            print(f"  Content codes - Header: {analysis.get('header', False)}, Hero: {analysis.get('hero', False)}, Body: {analysis.get('body', False)}, View Online: {analysis.get('view_online', False)}, Footer: {analysis.get('footer', False)}")
            print(f"  Links: {analysis.get('num_links', 0)}, Images: {analysis.get('num_images', 0)}")
            print(f"  Has offer keywords: {analysis.get('has_offer_keywords', False)}")
            print(f"  Has phone: {analysis.get('has_phone', False)}")
            print(f"  Has footer content: {analysis.get('has_footer_content', False)}")
    
    print("\n" + "="*80)
    print("ANALYZING PROBLEMATIC EMAILS (Low Performance Batch)")
    print("="*80)
    
    problematic_analyses = []
    for eml_path in problematic_emails:
        if Path(eml_path).exists():
            analysis = analyze_email_structure(eml_path)
            problematic_analyses.append(analysis)
            print(f"\n{analysis['file_name']}:")
            print(f"  HTML size: {analysis['html_size']:,} chars")
            print(f"  DOCTYPE: {analysis.get('html_doctype', 'N/A')}")
            print(f"  HTML tag case: {analysis.get('html_tag_case', 'N/A')}")
            print(f"  Content codes - Header: {analysis.get('header', False)}, Hero: {analysis.get('hero', False)}, Body: {analysis.get('body', False)}, View Online: {analysis.get('view_online', False)}, Footer: {analysis.get('footer', False)}")
            print(f"  Links: {analysis.get('num_links', 0)}, Images: {analysis.get('num_images', 0)}")
            print(f"  Has offer keywords: {analysis.get('has_offer_keywords', False)}")
            print(f"  Has phone: {analysis.get('has_phone', False)}")
            print(f"  Has footer content: {analysis.get('has_footer_content', False)}")
    
    # Compare averages
    print("\n" + "="*80)
    print("COMPARISON SUMMARY")
    print("="*80)
    
    if good_analyses and problematic_analyses:
        good_avg = {}
        prob_avg = {}
        
        for key in ['html_size', 'num_links', 'num_images', 'body_text_length']:
            good_avg[key] = sum(a.get(key, 0) for a in good_analyses) / len(good_analyses)
            prob_avg[key] = sum(a.get(key, 0) for a in problematic_analyses) / len(problematic_analyses)
        
        print(f"\nAverage HTML size:")
        print(f"  Good emails: {good_avg['html_size']:,.0f} chars")
        print(f"  Problematic: {prob_avg['html_size']:,.0f} chars")
        
        print(f"\nAverage links:")
        print(f"  Good emails: {good_avg['num_links']:.1f}")
        print(f"  Problematic: {prob_avg['num_links']:.1f}")
        
        print(f"\nContent codes detection (regex):")
        for code_type in ['header', 'hero', 'body', 'view_online', 'footer']:
            good_count = sum(1 for a in good_analyses if a.get(code_type, False))
            prob_count = sum(1 for a in problematic_analyses if a.get(code_type, False))
            print(f"  {code_type}: Good={good_count}/{len(good_analyses)}, Problematic={prob_count}/{len(problematic_analyses)}")
        
        print(f"\nHTML structure differences:")
        good_doctype = [a.get('html_doctype', '') for a in good_analyses]
        prob_doctype = [a.get('html_doctype', '') for a in problematic_analyses]
        print(f"  Good DOCTYPE: {set(good_doctype)}")
        print(f"  Problematic DOCTYPE: {set(prob_doctype)}")
        
        good_case = [a.get('html_tag_case', '') for a in good_analyses]
        prob_case = [a.get('html_tag_case', '') for a in problematic_analyses]
        print(f"  Good HTML tag case: {set(good_case)}")
        print(f"  Problematic HTML tag case: {set(prob_case)}")

if __name__ == '__main__':
    main()

