"""D65 colorimetry for the 400–700 nm oil measurements and their display equivalents."""
import hashlib
from pathlib import Path

import numpy as np


SOURCES = Path(__file__).resolve().parents[1] / "sources"
WHITE = np.array([.95047, 1., 1.08883])
XYZ_TO_RGB = np.array([[3.2404542, -1.5371385, -.4985314],
                       [-.9692660, 1.8760108, .0415560],
                       [.0556434, -.2040259, 1.0572252]])


def daylight(wavelengths):
    def checked(name, digest):
        path = SOURCES/name
        assert hashlib.md5(path.read_bytes()).hexdigest() == digest
        return np.loadtxt(path, delimiter=",")
    observer = checked("CIE_xyz_1931_2deg.csv", "17cca777db64b17170f06f67ce9d3ab7")
    illuminant = checked("CIE_std_illum_D65.csv", "03d4eb9b837c60671627c946fb534deb")
    # Interpolate within the measured interval. Extend the end samples to the limits of
    # the observer for the small missing tails, and normalize a white reflector to D65.
    x = observer[:,0]
    bases = np.asarray([np.interp(x,wavelengths,band) for band in np.eye(len(wavelengths))])
    light = np.interp(x,illuminant[:,0],illuminant[:,1])
    integrals = np.trapezoid(bases[:,:,None]*observer[None,:,1:]*light[None,:,None],x,axis=1).T
    return WHITE[:,None]*integrals/integrals.sum(axis=1)[:,None]


def srgb(xyz):
    linear = np.asarray(xyz) @ XYZ_TO_RGB.T
    return np.where(linear <= .0031308, 12.92*linear, 1.055*np.maximum(linear,0)**(1/2.4)-.055)


def srgb_to_xyz(rgb):
    rgb = np.asarray(rgb, dtype=float)
    linear = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
    return linear @ np.linalg.inv(XYZ_TO_RGB).T


def lab(xyz):
    rel = xyz/WHITE
    d = 6/29
    a = np.where(rel > d**3, np.cbrt(rel), rel/(3*d*d)+4/29)
    x,y,z = np.moveaxis(a,-1,0)
    return np.stack([116*y-16, 500*(x-y), 200*(y-z)],axis=-1)


def delta_e00(reference, sample):
    l1,a1,b1 = np.moveaxis(np.asarray(reference,dtype=float),-1,0)
    l2,a2,b2 = np.moveaxis(np.asarray(sample,dtype=float),-1,0)
    mean_chroma = .5*(np.hypot(a1,b1)+np.hypot(a2,b2))
    g = .5*(1-np.sqrt(mean_chroma**7/(mean_chroma**7+25**7)))
    a1,a2 = a1*(1+g),a2*(1+g)
    c1,c2 = np.hypot(a1,b1),np.hypot(a2,b2)
    h1,h2 = np.mod(np.degrees(np.arctan2(b1,a1)),360),np.mod(np.degrees(np.arctan2(b2,a2)),360)
    h1,h2 = np.where(c1==0,0,h1),np.where(c2==0,0,h2)
    delta = h2-h1
    crosses_zero = abs(delta) > 180+1e-12
    dh = np.where(crosses_zero,delta-np.sign(delta)*360,delta)
    dh = np.where(c1*c2==0,0,dh)
    mid_hue = .5*(h1+h2)
    mid_hue = np.where(crosses_zero,mid_hue+np.where(mid_hue<180,180,-180),mid_hue)
    mid_hue = np.where(c1*c2==0,h1+h2,mid_hue)
    lbar,cbar = .5*(l1+l2),.5*(c1+c2)
    angle = np.radians(mid_hue)
    t = (1-.17*np.cos(angle-np.radians(30))+.24*np.cos(2*angle)
         +.32*np.cos(3*angle+np.radians(6))-.20*np.cos(4*angle-np.radians(63)))
    dl = (l2-l1)/(1+.015*(lbar-50)**2/np.sqrt(20+(lbar-50)**2))
    dc = (c2-c1)/(1+.045*cbar)
    dh = 2*np.sqrt(c1*c2)*np.sin(np.radians(.5*dh))/(1+.015*cbar*t)
    rotation = (-2*np.sqrt(cbar**7/(cbar**7+25**7)) *
                np.sin(np.radians(60*np.exp(-((mid_hue-275)/25)**2))))
    return np.sqrt(np.maximum(0,dl*dl+dc*dc+dh*dh+rotation*dc*dh))


def verify(reference_file):
    assert hashlib.sha256(reference_file.read_bytes()).hexdigest() == "44aebb39107128328add54fbef5ac8ee89909e50508f448a1580adea2058a4b8"
    rows = np.loadtxt(reference_file)
    assert rows.shape == (34,7)
    errors = delta_e00(rows[:,:3],rows[:,3:6])
    np.testing.assert_allclose(errors,rows[:,6],rtol=0,atol=.000051)
    np.testing.assert_allclose(errors,delta_e00(rows[:,3:6],rows[:,:3]),rtol=0,atol=1e-11)
    return float(abs(errors-rows[:,6]).max())
