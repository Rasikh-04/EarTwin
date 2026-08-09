So, first things first. `fazool` was a seniors attempt at something. they developed two apps one clinic app and one screening app. and they tried to develop a simulation for ear and mapping some of its disorders onto to it. it didn't go well. it was awful really and useless. some weeks ago we developed a POC for brain simulation and mapping some of its disorders clearly using open data and simulated it based in nextjs. which would later turn into a digital twin in a desktop application with proper research dataset and structures, models and testing/scaling,etc. but now the instructor told us to do a few things. the seniors handed us code and you can see the problems (only architectural) in the attached document- it's so horrible as a product otherwise or whatever it is. now the instructor wants us to make a web-based ear simulation application, with all the disorders currently mapped out in the senior's project and present it to him in deployed state. now we'd like to argue a few things: their code is a mess, we've gone through it before and it didn't make any sense keeping their work. we demonstrated the brain thingy quite nicely and can begin developing it properly as desktop application with the right direction from him. we can start ear part first as we start desktop application (Note: the both are to be integrate in one application at the very end - think of it like beginning of a human digital twin software). so point that ear can be done as web based and deployed under same parameters as the brain part was done but it'll be discarded anyhow. 



Question for the instructor for clarity on what he told us to do:
We went through the seniors' code before and architecturally it's unusable, no shared patient model, four disconnected stacks, hardcoded prod secrets, zero tests, dead duplicate backends. Sir, I'd like you to confirm that:
You want us to build a new web-based ear visualisation + disorder mapping (not reuse the seniors' code), deployed the same way as our brain POC? 
And for their existing clinic app (AudiMed) and screening app (AudioCare)... do we leave those untouched, or do you want them deployed/released too, and if so, how?


so now we're making the nextjs version for ear visualisation and disorder mapping. 
in order to do that we need to gather the following details first:
- how was the previous work implemeted (check `/home/rasikh/Projects/fazool/ARCHITECTURE_REVIEW.md`). 
- what database is being used (there's a remote server too credentials are within the config files within). check the structure briefly.
- what type of disorders are being used. list them all so they can be implemented on nextjs application.
- collect patient details as needed.
- everything will be preprocessed and go with the nextjs application (follow the pattern for BrainTwin POC - check memory files for BrainTwin and briefly look at directory structure)
- if there's any more public data required to be downloaded like we did with BrainTwin (which was started from scratch), list it out. 
- define a image or a 3d model to be used for ears and head. 

that's everything to be done before getting started with planning and developing the actual POC for ear visualisation and disorder mapping 

NOTES: we are not following the deprecated structure of the previous attempts by seniors. not following their static rendering or whatever. this is supposed to be done anew and following the idea and architecture of the BrainTwin which was POC and is far more refined. so discard anything related to architecture, rendering, data structures, etc. from `/home/rasikh/Projects/fazool*`. only grabbing the disorder types, patient data if suitable and similar stuff mention above...

ask any questions if needed. you have EarTwin workspace for the implementation after this. use EarTwin/docs folder for documentation (define before implementation)

<!-- No synthetic data. NHANES and De-Identified seniors' data. The thing is that the data is associated with a clinic and their actual patients. for which they need the actual details for those patients as well (at a later production stage). so do that in two ways: NHANES data first and lock the actual patient's data behind a login. store login within env variables or if and only if we are using a database for this (considering how braintwin was without database) then we can store login within database as well as the cases. whatever is suitable. So basically we are hidding the identification not the cases which would be de-identified public or clinic's.  -->