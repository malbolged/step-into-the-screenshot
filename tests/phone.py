# Emulated hand-held phone photo of a 1280x800 picture shown full screen on an LCD.
import cv2,numpy as np
def photo(im,seed,curve=0):          # curve: how curved the monitor is, as (width of the picture) / (radius); 0 is flat
    r=np.random.default_rng(seed); U=r.uniform; info={}
    lin=(im.astype(np.float32)/255)**2.2
    S=np.zeros((2400,3840,3),np.float32)                       # every screen pixel becomes three coloured stripes
    big=np.repeat(np.repeat(lin,3,0),3,1)
    for c,o in((2,0),(1,1),(0,2)): S[:,o::3,c]=big[:,o::3,c]*3
    S[2::3]*=.55                                               # dark line between pixel rows
    S*=(np.linspace(U(.85,1),U(.85,1),3840)[None,:,None]*np.linspace(U(.85,1),U(.85,1),2400)[:,None,None]).astype(np.float32)
    S=cv2.GaussianBlur(S,(0,0),U(.7,1.5))                      # lens and focus blur
    W,H=4032,3024; fill=U(.74,.95); w=W*fill; h=w*.625; cx,cy=W/2+U(-.02,.02)*W,H/2+U(-.05,.05)*H
    rx,ry,rz=np.radians([U(-14,14),U(-18,18),U(-4,4)]); f=1.25*W
    Rm=cv2.Rodrigues(np.array([rx,0,0]))[0]@cv2.Rodrigues(np.array([0,ry,0]))[0]@cv2.Rodrigues(np.array([0,0,rz]))[0]
    P=np.array([[-w/2,-h/2,0],[w/2,-h/2,0],[w/2,h/2,0],[-w/2,h/2,0]])@Rm.T; P[:,2]+=f
    q=np.stack([P[:,0]/P[:,2]*f+cx,P[:,1]/P[:,2]*f+cy],1).astype(np.float32)
    Hm=np.linalg.inv(cv2.getPerspectiveTransform(np.float32([[0,0],[3840,0],[3840,2400],[0,2400]]),q))
    yy,xx=np.mgrid[:H,:W].astype(np.float32); k=U(-.02,.02); dx,dy=(xx-W/2)/(W/2),(yy-H/2)/(W/2); g=1+k*(dx*dx+dy*dy)   # lens bending
    X,Y=W/2+(xx-W/2)*g,H/2+(yy-H/2)*g; d=Hm[2,0]*X+Hm[2,1]*Y+Hm[2,2]
    mx,my=((Hm[0,0]*X+Hm[0,1]*Y+Hm[0,2])/d).astype(np.float32),((Hm[1,0]*X+Hm[1,1]*Y+Hm[1,2])/d).astype(np.float32)
    if curve:                                                  # the sides come towards the camera; find by repetition which screen spot each photo spot sees
        rad=w/curve; Rf=Rm.T.astype(np.float32)
        for _ in range(8):
            s_=(mx/3840-.5)*w; v=(my/2400-.5)*h; Q=np.stack([rad*np.sin(s_/rad),v,-rad*(1-np.cos(s_/rad))],-1).astype(np.float32)@Rf; Q[...,2]+=f; F=np.stack([s_,v,0*v],-1).astype(np.float32)@Rf; F[...,2]+=f
            X2=X-(Q[...,0]/Q[...,2]-F[...,0]/F[...,2])*f; Y2=Y-(Q[...,1]/Q[...,2]-F[...,1]/F[...,2])*f; d=Hm[2,0]*X2+Hm[2,1]*Y2+Hm[2,2]
            mx,my=((Hm[0,0]*X2+Hm[0,1]*Y2+Hm[0,2])/d).clip(-2000,6000).astype(np.float32),((Hm[1,0]*X2+Hm[1,1]*Y2+Hm[1,2])/d).clip(-2000,5000).astype(np.float32)
    frame=cv2.copyMakeBorder(S,90,90,90,90,0,value=(.01,.01,.01)); wall=[float(U(.03,.3)) for _ in range(3)]
    I=cv2.remap(frame,mx+90,my+90,cv2.INTER_LINEAR,borderMode=0,borderValue=wall)
    for _ in range(r.integers(0,3)):                           # reflections: a window or lamp
        gx,gy,a,b=U(0,W),U(0,H),U(150,700),U(150,700); m=np.zeros((H//8,W//8),np.float32); cv2.rectangle(m,(int((gx-a)/8),int((gy-b)/8)),(int((gx+a)/8),int((gy+b)/8)),1,-1)
        I+=cv2.resize(cv2.GaussianBlur(m,(0,0),U(6,40)),(W,H))[...,None]*U(.03,.25)
    L=int(U(1,6)); K=np.zeros((9,9),np.float32); t=U(0,np.pi); cv2.line(K,(4,4),(int(round(4+L*.7*np.cos(t))),int(round(4+L*.7*np.sin(t)))),1); I=cv2.filter2D(I,-1,K/K.sum())   # hand shake
    I*=np.array([U(.85,1.15),1,U(.85,1.15)],np.float32)*U(.6,1.15)  # colour cast, exposure
    n=U(.0004,.002); I=I+r.standard_normal(I.shape,np.float32)*np.sqrt(np.maximum(I,0)*n+n*n*4); I=np.clip(I,0,1)
    B=np.zeros((H,W),np.float32); B[0::2,0::2]=I[0::2,0::2,2]; B[0::2,1::2]=I[0::2,1::2,1]; B[1::2,0::2]=I[1::2,0::2,1]; B[1::2,1::2]=I[1::2,1::2,0]   # one colour per sensor dot
    o=cv2.cvtColor((B*65535).astype(np.uint16),cv2.COLOR_BayerBG2BGR).astype(np.float32)/65535
    o=o**(1/2.2)*255; o=cv2.bilateralFilter(o,5,U(8,25),2); o=o+U(.3,1.2)*(o-cv2.GaussianBlur(o,(0,0),U(1,2)))      # phone cleaning and sharpening
    o=np.clip(o,0,255).astype(np.uint8)
    if r.random()<.3: o=cv2.resize(o,(1600,1200),interpolation=cv2.INTER_AREA); info['small']=1    # sent through a messenger
    return cv2.imdecode(cv2.imencode('.jpg',o,[1,int(U(70,94))])[1],1),info
if __name__=='__main__':
    import sys,glob,os
    from multiprocessing import Pool
    D,S,part,parts=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4]); cv2.setNumThreads(2)
    for j,f in enumerate(sorted(glob.glob(D+'/q_*.png'))):
        if j%parts==part and not os.path.exists(D+'/p_'+os.path.basename(f)[2:-4]+'.jpg'):
            cv2.imwrite(D+'/p_'+os.path.basename(f)[2:-4]+'.jpg',photo(cv2.imread(f),S*1000+j)[0],[1,95])
