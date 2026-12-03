import {HeartPulse, FileText, Layers3, MessagesSquare, Clock3, ShieldCheck, ArrowUpRight, Sparkles, Stethoscope} from 'lucide-react';

export function Brand(){
  return <div className="brand"><span className="brand-mark"><HeartPulse size={24} strokeWidth={2}/></span><span>MedFusion<span className="brand-dot">.</span></span></div>;
}

export function NavigationIcon({name}){
  const icons={documents:FileText,overview:Layers3,chat:MessagesSquare,history:Clock3,access:ShieldCheck};
  const Icon=icons[name]||FileText;
  return <Icon size={19} strokeWidth={1.7} aria-hidden="true"/>;
}

export function PageHero({section='documents',doctor=false}){
  const content={
    documents:['A clearer picture of your health.','Bring your reports together. Explore extracted findings and keep the original evidence close.'],
    overview:['The details, brought together.','See measurements and imaging findings side by side, with a clear path back to each source.'],
    chat:['A conversation with your records.','Ask in your own words. Explore explanations grounded in the documents you have analyzed.'],
    history:['Your story, over time.','Keep important notes and medical records organized in one easy-to-follow timeline.'],
    access:['Shared on your terms.','Choose who can review your records. Approve a request or revoke access whenever you need to.']
  };
  const [title,description]=doctor?['More context. Better-informed review.','Explore records your patients have shared, add review notes, and keep the supporting evidence in view.']:content[section]||content.documents;
  return <section className="workspace-hero"><div className="hero-copy"><span className="hero-kicker">{doctor?<Stethoscope size={15}/>:<Sparkles size={15}/>} {doctor?'YOUR CLINICAL WORKSPACE':'YOUR CONNECTED HEALTH WORKSPACE'}</span><h2>{title}</h2><p>{description}</p><span className="hero-caption"><ShieldCheck size={15}/> Source-linked information <span className="caption-dot"/> Clinician review matters</span></div><div className="hero-art" aria-hidden="true"><div className="hero-orbit orbit-one"/><div className="hero-orbit orbit-two"/><div className="art-tile tile-back"><Layers3 size={23}/><div className="art-lines"><i/><i/></div></div><div className="art-tile tile-front"><span className="art-icon"><HeartPulse size={27}/></span><div className="art-lines"><i/><i/><i/></div><svg viewBox="0 0 190 42" className="pulse-line"><path d="M0 26H39L48 16 58 33 73 6 86 36 97 22 105 26H190" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/></svg><span className="art-tag"><ArrowUpRight size={13}/> Records in focus</span></div><div className="art-spark"><Sparkles size={17}/></div></div></section>;
}
