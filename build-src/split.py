import sys,re

def blocks(s):
    i=0;n=len(s);out=[]
    while i<n:
        if s[i].isspace(): i+=1;continue
        if s.startswith('/*',i):
            j=s.index('*/',i)+2; out.append(('comment',s[i:j])); i=j; continue
        # read prelude
        j=i
        while j<n and s[j] not in '{;':
            if s[j] in '"\'':
                q=s[j]; j+=1
                while s[j]!=q: j+= 2 if s[j]=='\\' else 1
            j+=1
        if j>=n: break
        if s[j]==';': out.append(('stmt',s[i:j+1])); i=j+1; continue
        depth=0;k=j
        while True:
            c=s[k]
            if c in '"\'':
                q=c;k+=1
                while s[k]!=q: k+= 2 if s[k]=='\\' else 1
            elif c=='{': depth+=1
            elif c=='}':
                depth-=1
                if depth==0: break
            k+=1
        out.append(('block',s[i:k+1])); i=k+1
    return out
if __name__=='__main__':
    css=open(sys.argv[1]).read()
    for t,b in blocks(css):
        cls=sorted(set(re.findall(r'\.([a-z][a-z0-9-]*)',b)))[:6]
        print(t,len(b),b[:40].replace('\n',' '),cls)
