"""Parse a conservative LaTeX subset without repairing characters or operations."""
import re
import unicodedata

def parse(latex):
    text=re.sub(r'\\(?:left|right)\b','',latex)
    text=re.sub(r'\\[,!;:]','',text).strip().rstrip('.,')
    tokens=re.findall(r'\\[A-Za-z]+|\d+(?:\.\d+)?|[^\s]',text)
    position=0
    def peek(): return tokens[position] if position<len(tokens) else None
    def take():
        nonlocal position
        if position>=len(tokens): raise ValueError('Unexpected end')
        value=tokens[position];position+=1;return value
    def text_group():
        if take()!='{': raise ValueError('Expected text group')
        depth=1;parts=[]
        while depth:
            token=take()
            if token=='{': depth+=1
            if token=='}': depth-=1
            if depth: parts.append(token)
        # Preserve printed words using the original macro body, never a reference string.
        return parts
    def expr():
        left=addition()
        if peek()=='=':
            take();return ['eq',left,addition()]
        return left
    def addition():
        values=[term()]
        while peek()=='+': take();values.append(term())
        return values[0] if len(values)==1 else ['add',*values]
    def term():
        values=[atom()]
        while peek() is not None and peek() not in {'}',')',']','=','+'}:
            if peek()=='/':
                take();left=values[0] if len(values)==1 else ['mul',*values]
                values=[['div',left,atom()]]
            else:
                if peek() in {'*','\\cdot','\\times'}: take()
                values.append(atom())
        return values[0] if len(values)==1 else ['mul',*values]
    def atom():
        token=take()
        if token in {'{','('}:
            value=expr()
            if take()!=('}' if token=='{' else ')'): raise ValueError('Unbalanced group')
        elif token in {'\\frac','\\dfrac','\\tfrac'}: value=['div',atom(),atom()]
        elif token=='\\sqrt': value=['sqrt',atom()]
        elif token=='\\log':
            base=None
            if peek()=='_': take();base=atom()
            value=['log',base,atom()]
        elif token in {'\\mathrm','\\mathit','\\mathbf','\\mathsf'}: value=atom()
        elif token=='\\varepsilon': value='ε'
        elif token=='\\epsilon': value='ϵ'
        elif token=='\\star': value='⋆'
        elif token.startswith('TEXTTOKEN'):
            value=text_values[token]
        elif token.startswith('\\') or token in {'}',')','=','/','+','_','^'}:
            raise ValueError('Unsupported token '+token)
        else: value=token
        while peek() in {'_','^'}:
            kind=take()
            value=['sub' if kind=='_' else 'pow',value,atom()]
        return value
    text_values={}
    def replace_text(match):
        key='TEXTTOKEN'+str(len(text_values))
        text_values[key]=' '.join(unicodedata.normalize('NFC',match.group(1)).split())
        return '\\'+key
    text=re.sub(r'\\(?:text|mbox)\{([^{}]*)\}',replace_text,text)
    tokens=re.findall(r'\\TEXTTOKEN\d+|\\[A-Za-z]+|\d+(?:\.\d+)?|[^\s]',text)
    tokens=[t[1:] if t.startswith('\\TEXTTOKEN') else t for t in tokens]
    result=expr()
    if position!=len(tokens): raise ValueError('Unconsumed tokens')
    return result

def flags(latex,context=''):
    result=[]
    try: tree=parse(latex)
    except ValueError as error:
        tree=None;result.append('unsupported_or_invalid_latex:'+str(error))
    if re.search(r'\^\{?(?:\\star|\*)',latex) and '*' in context:
        result.append('superscript_star_vs_text_operator_disagreement')
    if re.search(r'T_\{?s',latex) and re.search(r'\bT[Ss]\b',context):
        result.append('subscript_case_requires_source_review')
    return tree,result
