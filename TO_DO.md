# WEB-DESIGN STUFF

[] Hero page


[] Search / Filter engine
    Search / Filter By:
    [] number of atoms (slider)
    [] functional groups
    [] Charge
    [] purpose in parent publications
    [] Natural/synthetic
    [] Photophysical properties / absorption maxima (if any)
    [] Publications that used this ncAA (max 10, prioritise high citations + emphasis on the ncAA)

    [] pKa
    [] Skeleton class (alpha, beta, gamma, other?)
    [] empirical formula/elemental composition
    [] mass
    [] keyword annotation (PTM, fluorophore, redox, coordinating etc)
    [] CAS number of the parent amino acid
    [] Whether or not it is based on a canonical AA +/- some leaving atoms

To get all of this data, do not calculate anything yourself, get CCD codes from /home/eugene/FrankenSite/.FrankenParam_Dataset_Inputs and use websearches to get data. 
Use https://mondet.tuebingen.mpg.de/ and https://www.rcsb.org/ 


[] Cards on main page
    [] CCD Code of ncAA
    [] More human-interpretable name (like N-Methyl Histidine)
    [] Chemdraw-style (I like octet as a program) diagram of molecule, show how ncAA connects with rest of backbone, de-emphasise surrounding backbone
    [] View Report + Download Files buttons (note that only LIB, MOL2 and FRCMOD files should be downloaded, not TLEAP outputs)
    [] Upvote (this will prioritise parameterisation at a higher level of theory)
    [] Report a problem


# WEB BACKEND STUFF

[] Work out how to host all of the dataset
    [] we will host on lilis.bio.ed.ac.uk, need Chris (my PI) to do this or give access.
    [] Do we need to compress anything to make backend more wieldy, we may have enough space to hold all
    [] I want to be able to track the number of downloads for each ncAA