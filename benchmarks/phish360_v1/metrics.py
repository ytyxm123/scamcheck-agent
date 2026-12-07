"""Three-column predictions: unknown is never silently a true negative."""
import json
import re

PREDICTIONS=('phishing','legitimate','unknown')


def ratio(n,d):return n/d if d else None


def parse_prediction(answer):
    # Only the explicit structured tail is scored, never keyword guesses.
    candidates=re.findall(r'```(?:json)?\s*(\{.*?\})\s*```',answer,re.S)
    if not candidates:
        decoder=json.JSONDecoder()
        for m in re.finditer(r'\{\s*"prediction"',answer):
            try:value,end=decoder.raw_decode(answer[m.start():]);candidates.append(json.dumps(value))
            except ValueError:pass
    if not candidates:return {'prediction':'unknown','reason':'missing_structured_prediction','format_valid':False}
    try:
        value=json.loads(candidates[-1]);label=value.get('prediction')
        if label not in PREDICTIONS:raise ValueError()
        return {'prediction':label,'reason':'explicit_agent_output','format_valid':True}
    except (ValueError,AttributeError):return {'prediction':'unknown','reason':'invalid_structured_prediction','format_valid':False}


def score(records):
    matrix={g:{p:0 for p in PREDICTIONS} for g in PREDICTIONS[:2]}
    for record in records:
        if record['gold'] not in matrix:raise ValueError('Invalid gold label')
        if record['prediction'] not in PREDICTIONS:raise ValueError('Invalid predicted label')
        matrix[record['gold']][record['prediction']]+=1
    tp=matrix['phishing']['phishing'];fp=matrix['legitimate']['phishing']
    tn=matrix['legitimate']['legitimate'];fn=matrix['phishing']['legitimate']
    up=matrix['phishing']['unknown'];ul=matrix['legitimate']['unknown'];n=len(records);covered=n-up-ul
    precision=ratio(tp,tp+fp);recall=ratio(tp,tp+fn+up)
    f1=ratio(2*tp,2*tp+fp+fn+up)
    legit_f1=ratio(2*tn,2*tn+fn+fp+ul)
    return {'n':n,'TP':tp,'FP':fp,'TN':tn,'FN':fn,'unknown_phishing':up,'unknown_legitimate':ul,
        'confusion_matrix':matrix,'confusion_matrix_axes':{'rows':'official gold','columns':list(PREDICTIONS)},
        'accuracy':{'numerator':tp+tn,'denominator':n,'value':ratio(tp+tn,n)},
        'precision':{'numerator':tp,'denominator':tp+fp,'value':precision},
        'recall':{'numerator':tp,'denominator':tp+fn+up,'value':recall},
        'f1':{'numerator':2*tp,'denominator':2*tp+fp+fn+up,'value':f1},
        'legitimate_f1':{'numerator':2*tn,'denominator':2*tn+fn+fp+ul,'value':legit_f1},
        'macro_f1':(f1+legit_f1)/2 if f1 is not None and legit_f1 is not None else None,
        'false_positive_rate':{'numerator':fp,'denominator':tn+fp+ul,'value':ratio(fp,tn+fp+ul)},
        'false_negative_rate_explicit':{'numerator':fn,'denominator':tp+fn+up,'value':ratio(fn,tp+fn+up)},
        'phishing_miss_or_abstain_rate':{'numerator':fn+up,'denominator':tp+fn+up,'value':ratio(fn+up,tp+fn+up)},
        'coverage':{'numerator':covered,'denominator':n,'value':ratio(covered,n)},
        'selective_accuracy':{'numerator':tp+tn,'denominator':covered,'value':ratio(tp+tn,covered)},
        'unknown_note':'Unknown counts as incorrect in overall accuracy and as an abstained positive in class recall/F1; explicit FNR excludes unknown, miss-or-abstain reports it separately. Zero denominators are NOT_AVAILABLE/null.'}
